"""Candidate atomic checkout. No live routing; delivery policy is mandatory.
The injected delivery planner must reproduce coverage/rates and supply guarded rows.
"""
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
import os
from uuid import UUID, uuid4
from standard_serverless import Mutation
from standard_serverless.inventory import ReservationPlanner
from standard_serverless.store import wire
from .dynamo_checkout_values import price_lines, settle, payment_snapshot, invalid
from .dynamo_public import PublicEcommerceProjection


class CheckoutService:
    def __init__(self, storage, portal, delivery_planner, now=None):
        self.storage, self.portal, self.delivery = storage, portal, delivery_planner
        self.now = now or (lambda: datetime.now(timezone.utc).isoformat())

    def checkout(self, claims, payload, idempotency_key):
        if not isinstance(idempotency_key, str) or not 1 <= len(idempotency_key) <= 128:
            invalid('Checkout idempotency key required')
        actor, customer = self.portal.context(claims, payload.get('domain'))
        store = PublicEcommerceProjection(self.storage).store(payload['domain'])
        node = str(UUID(str(payload.get('node_id'))))
        request = deepcopy(payload)
        # Versioned fingerprint is independent of SQL JSON formatting; imported
        # legacy attempts cannot silently replay through a different algorithm.
        fingerprint = hashlib.sha256(json.dumps(wire(request), sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()).hexdigest()
        cached = self.storage.get('plataforma.idempotency_keys', {'idempotency_key': idempotency_key})
        if cached is not None:
            if (cached.get('actor_user_id') != actor or cached.get('request_tenant_id') != self.storage.scope.tenant_id
                    or cached.get('operation') != 'digital_sales.storefront.checkout'
                    or cached.get('fingerprint_format') != 'standard-checkout-v1' or cached.get('request_fingerprint') != fingerprint):
                invalid('Checkout idempotency conflict; do not duplicate an existing request')
            return deepcopy(cached['response_payload'])
        lines = price_lines(self.storage, payload.get('items'))
        currency = store['configuracion'].get('currency') or 'USD'
        money = self.storage.get('catalogo.monedas', {'codigo': currency})
        if money is None: invalid('Currency precision unavailable')
        subtotal = settle(self.storage, currency, lines, 0, money)['subtotal']
        # Never accept frontend fee, coverage decisions, pickup location or rate.
        delivery = self.delivery(store, node, payload.get('delivery_method_id'), payload.get('delivery', {}), subtotal)
        if (not isinstance(delivery, dict) or not {'snapshot', 'method_snapshot', 'fee', 'guards'} <= set(delivery)
                or not isinstance(delivery['guards'], list) or not delivery['guards']):
            invalid('Verified delivery contract unavailable')
        guards = delivery['guards']
        if any(not isinstance(guard, Mutation) or guard.before is None or guard.before != guard.after for guard in guards):
            invalid('Delivery read guards required')
        payment = {'method': payload.get('payment_method'), 'reference': payload.get('payment_reference'),
                   'methodId': payload.get('payment_method_id'), 'fields': payload.get('payment_fields', {})}
        payment = payment_snapshot(store['configuracion'], payment, delivery['snapshot'].get('kind') == 'PICKUP',
                                   stripe_environment=os.environ.get('NEXUS_STRIPE_MODE', 'test'))
        if payload.get('_exchange_rate'):
            invalid('Legacy exchange declaration conformance pending')
        amounts = settle(self.storage, currency, lines, delivery['fee'], money)
        stock_mutations, reservation_lines = ReservationPlanner(self.storage).reserve(node, [(line['product_id'], line['quantity']) for line in lines])
        tenant, company = self.storage.scope.tenant_id, self.storage.scope.company_id
        scope = {'tenant_id': tenant, 'empresa_id': company}
        order_id, reservation_id = str(uuid4()), str(uuid4())
        stamp, number = self.now(), 'ORD-' + order_id.replace('-', '')[:12].upper()
        third = self.storage.get('catalogo.terceros', {'id': customer})
        if third is None: invalid('Customer unavailable')
        order = {**scope, 'id': order_id, 'sucursal_id': node, 'cliente_id': customer, 'numero': number,
                 'estado': 'PENDING', 'moneda': currency, 'subtotal': amounts['subtotal'], 'tarifa_entrega': amounts['delivery_fee'],
                 'total': amounts['total'], 'cliente_snapshot': {'customer_id': customer, 'name': third['nombre']},
                 'entrega_snapshot': deepcopy(delivery['snapshot']), 'pago_snapshot': payment,
                 'metodo_entrega_id': str(payload['delivery_method_id']), 'metodo_entrega_snapshot': deepcopy(delivery['method_snapshot']),
                 'ventana_entrega_ref': 'immediate', 'metodo_entrega': 'realtime', 'reserva_inventario_ref': reservation_id,
                 'idempotency_key': idempotency_key, 'creado_por': actor, 'creado_en': stamp, 'actualizado_en': stamp, 'version': 1}
        result = {'id': order_id, 'number': number, 'status': 'PENDING', **amounts, 'reservation_ref': reservation_id, 'payment': deepcopy(payment)}
        reservation = {**scope, 'id': reservation_id, 'nodo_id': node, 'estado': 'ACTIVE', 'referencia_externa': order_id,
                       'idempotency_key': idempotency_key, 'creado_por': actor, 'creado_en': stamp, 'actualizado_en': stamp}
        mutations = [Mutation('operaciones.pedidos', {'id': order_id}, None, order),
                     Mutation('catalogo.reservas_inventario', {'id': reservation_id}, None, reservation)]
        for mutation in stock_mutations:
            mutation.after.update(actualizado_por=actor, actualizado_en=stamp)
        mutations.extend(stock_mutations)
        for line in reservation_lines:
            primary = {**scope, 'reserva_id': reservation_id, 'producto_id': line['product_id']}
            mutations.append(Mutation('catalogo.reserva_inventario_lineas', primary, None,
                                      {**primary, 'nodo_id': node, 'cantidad': line['quantity']}))
            change = next(m for m in stock_mutations if m.key['producto_id'] == line['product_id'])
            identifier = str(uuid4())
            mutations.append(Mutation('catalogo.movimientos_inventario', {'id': identifier}, None,
                                      {**scope, 'id': identifier, 'nodo_id': node, 'producto_id': line['product_id'], 'tipo': 'RESERVE',
                                       'cantidad': line['quantity'], 'anterior': change.before['reservado'], 'nuevo': change.after['reservado'],
                                       'motivo': 'STOREFRONT_CHECKOUT', 'referencia': reservation_id, 'actor_id': actor,
                                       'correlation_id': self.portal.correlation_id, 'creado_en': stamp}))
        products = set()
        for position, line in enumerate(lines, 1):
            identifier = str(uuid4())
            mutations.append(Mutation('operaciones.pedido_lineas', {'id': identifier}, None,
                                      {**scope, 'id': identifier, 'pedido_id': order_id, 'posicion': position,
                                       'producto_id': line['product_id'], 'producto_nombre': line['product_name'],
                                       'cantidad': line['quantity'], 'precio_unitario': line['unit_price'],
                                       'subtotal': line['subtotal'], 'variante_snapshot': deepcopy(line['variant'])}))
            products.add(line['product_id'])
        if payment.get('reference'):
            primary = {**scope, 'referencia': payment['reference']}
            mutations.append(Mutation('administracion.referencias_pago_reportadas', primary, None,
                                      {**primary, 'pedido_id': order_id, 'creado_en': stamp}))
        event_id = str(uuid4())
        mutations.append(Mutation('operaciones.pedido_eventos', {'id': event_id}, None,
                                  {**scope, 'id': event_id, 'pedido_id': order_id, 'estado_anterior': None, 'estado_nuevo': 'PENDING',
                                   'motivo': 'STOREFRONT_CHECKOUT', 'detalle': None, 'actor_id': actor,
                                   'correlation_id': self.portal.correlation_id, 'creado_en': stamp}))
        mutations.append(Mutation('plataforma.idempotency_keys', {'idempotency_key': idempotency_key}, None,
                                  {'idempotency_key': idempotency_key, 'actor_user_id': actor, 'request_tenant_id': tenant,
                                   'operation': 'digital_sales.storefront.checkout', 'resource_id': order_id, 'request_fingerprint': fingerprint,
                                   'fingerprint_format': 'standard-checkout-v1', 'response_payload': deepcopy(result), 'response_body': {}, 'created_at': stamp}))
        mutations.append(self.portal.audit(actor, 'pedido', order_id, 'digital_sales.storefront.checkout'))
        # Read guards ensure catalog/configuration cannot change between price calculation and commit.
        watched = [('ventas_digitales.tiendas', {'id': store['id']}, store), ('catalogo.terceros', {'id': customer}, third)]
        watched.extend(('catalogo.productos', {'id': identifier}, next(line['_source_product'] for line in lines if line['product_id'] == identifier)) for identifier in sorted(products))
        watched.append(('catalogo.monedas', {'codigo': currency}, money))
        identities = [row for row in self.storage.query('ventas_digitales.cliente_identidades') if row['user_id'] == actor and row['cliente_id'] == customer]
        if len(identities) != 1: invalid('Customer identity changed')
        watched.append(('ventas_digitales.cliente_identidades', {**scope, 'cliente_id': customer}, identities[0]))
        mutations.extend(Mutation(table, primary, record, deepcopy(record)) for table, primary, record in watched)
        mutations.extend(guards)
        # BoundStore checks duplicate keys, max transaction size, runtime state,
        # every old record, new reference and request key in this same commit.
        self.storage.transact(mutations, uuid4().hex)
        return result
