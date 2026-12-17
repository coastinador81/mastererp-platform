"""Candidate customer portal service; identity callback must use verified control-plane identity.
No HTTP routing is activated here. All writes still require BoundStore's ACTIVE guard.
"""
from copy import deepcopy
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
import hashlib
import json
import re
from uuid import UUID, uuid4
from tenant_security.http import HttpError
from standard_serverless import Mutation
from .dynamo_public import PublicEcommerceProjection


def fail(status, message):
    raise HttpError(status, message, code={400: 'invalid_request', 404: 'not_found', 409: 'conflict'}[status])


def text(value, minimum, maximum):
    if not isinstance(value, str) or not minimum <= len(value.strip()) <= maximum or any(ord(char) < 32 for char in value):
        fail(400, 'Invalid text field')
    return value.strip()


class CustomerPortalService:
    def __init__(self, storage, actor_from_verified_claims, correlation_id, now=None):
        self.storage = storage
        self.resolve_actor = actor_from_verified_claims
        self.correlation_id = str(UUID(correlation_id))
        self.now = now or (lambda: datetime.now(timezone.utc).isoformat())

    def context(self, claims, domain):
        PublicEcommerceProjection(self.storage).store(domain)
        actor = str(UUID(str(self.resolve_actor(claims))))
        identities = [row for row in self.storage.query('ventas_digitales.cliente_identidades') if row['user_id'] == actor]
        if len(identities) != 1: fail(404, 'Customer not found')
        return actor, identities[0]['cliente_id']

    def scoped_key(self, customer):
        return {'tenant_id': self.storage.scope.tenant_id, 'empresa_id': self.storage.scope.company_id, 'cliente_id': customer}

    def audit(self, actor, entity, entity_id, action):
        identifier = str(uuid4())
        return Mutation('auditoria.events', {'id': identifier}, None,
                        {'id': identifier, 'tenant_id': self.storage.scope.tenant_id, 'actor_user_id': actor,
                         'module_code': '2.3-ecommerce', 'entity_type': entity, 'entity_id': entity_id,
                         'action': action, 'correlation_id': self.correlation_id, 'metadata': {}, 'created_at': self.now()})

    def commit(self, mutations):
        self.storage.transact(mutations, uuid4().hex)

    def customer_read(self, claims, domain, section, item_id=None, limit=25):
        _, customer = self.context(claims, domain)
        if type(limit) is not int or not 1 <= limit <= 100: fail(400, 'Invalid limit')
        if section == 'profile':
            third = self.storage.get('catalogo.terceros', {'id': customer})
            if third is None: fail(404, 'Customer not found')
            profile = self.storage.get('ventas_digitales.cliente_perfiles', self.scoped_key(customer)) or {}
            return {'id': customer, 'name': third['nombre'], 'code': third['codigo'], 'phone': profile.get('telefono'),
                    'birthDate': profile.get('fecha_nacimiento'), 'photoUrl': profile.get('foto_url')}
        if section == 'addresses':
            rows = [row for row in self.storage.query('ventas_digitales.cliente_direcciones') if row['cliente_id'] == customer]
            rows.sort(key=lambda row: (not row['predeterminada'], row['creado_en']))
            return [self.address_view(row) for row in rows]
        if section != 'orders': fail(400, 'Invalid section')
        orders = [row for row in self.storage.query('operaciones.pedidos') if row['cliente_id'] == customer
                  and (item_id is None or row['id'] == str(item_id))]
        orders.sort(key=lambda row: row['creado_en'], reverse=True)
        lines = self.storage.query('operaciones.pedido_lineas')
        views = []
        for order in orders[:limit]:
            items = sorted([row for row in lines if row['pedido_id'] == order['id']], key=lambda row: row['posicion'])
            views.append({'id': order['id'], 'number': order['numero'], 'version': order['version'], 'status': order['estado'],
                          'currency': order['moneda'], 'total': order['total'], 'delivery': deepcopy(order['entrega_snapshot']),
                          'payment': deepcopy(order['pago_snapshot']), 'created_at': order['creado_en'], 'updated_at': order['actualizado_en'],
                          'items': [{'id': row['id'], 'product_id': row['producto_id'], 'name': row['producto_nombre'],
                                     'quantity': row['cantidad'], 'unit_price': row['precio_unitario'], 'subtotal': row['subtotal']} for row in items]})
        if item_id is not None:
            if not views: fail(404, 'Order not found')
            return views[0]
        return views

    @staticmethod
    def address_view(row):
        return {key: row.get(source) for key, source in [('id', 'id'), ('label', 'etiqueta'), ('address', 'direccion'),
                ('zone', 'zona'), ('unit', 'unidad'), ('reference', 'referencia'), ('latitude', 'latitud'),
                ('longitude', 'longitud'), ('default', 'predeterminada'), ('version', 'version')]}

    def update_profile(self, claims, domain, payload):
        actor, customer = self.context(claims, domain)
        name = text(payload.get('name'), 1, 200)
        phone = payload.get('phone')
        if phone is not None and (not isinstance(phone, str) or not re.fullmatch(r'\+[1-9][0-9]{6,14}', phone)):
            fail(400, 'International phone required')
        birth = payload.get('birthDate')
        if birth is not None:
            try: birthday = date.fromisoformat(birth)
            except (TypeError, ValueError): fail(400, 'Invalid birth date')
            today = date.fromisoformat(self.now()[:10])
            if (today.year - birthday.year - ((today.month, today.day) < (birthday.month, birthday.day))) < 13:
                fail(400, 'Invalid birth date')
        photo = payload.get('photoUrl') or None
        if photo is not None and (not isinstance(photo, str) or not photo.startswith('https://') or len(photo) > 1000):
            fail(400, 'Invalid photo URL')
        old = self.storage.get('catalogo.terceros', {'id': customer})
        if old is None: fail(404, 'Customer not found')
        before = self.storage.get('ventas_digitales.cliente_perfiles', self.scoped_key(customer))
        profile = {**(before or self.scoped_key(customer)), 'telefono': phone, 'fecha_nacimiento': birth, 'foto_url': photo, 'actualizado_en': self.now()}
        self.commit([Mutation('catalogo.terceros', {'id': customer}, old, {**old, 'nombre': name, 'version': old['version'] + 1}),
                     Mutation('ventas_digitales.cliente_perfiles', self.scoped_key(customer), before, profile),
                     self.audit(actor, 'cliente', customer, 'storefront.customer.profile.update')])
        return self.customer_read(claims, domain, 'profile')

    def save_address(self, claims, domain, payload, address_id=None):
        actor, customer = self.context(claims, domain)
        fields = {key: text(payload.get(source), lower, upper) for key, source, lower, upper in
                  [('etiqueta', 'label', 1, 60), ('direccion', 'address', 5, 500), ('zona', 'zone', 2, 120)]}
        for key, source, maximum in [('unidad', 'unit', 120), ('referencia', 'reference', 300)]:
            fields[key] = text(payload[source], 0, maximum) or None if payload.get(source) is not None else None
        try:
            latitude, longitude = Decimal(str(payload['latitude'])), Decimal(str(payload['longitude']))
            if not latitude.is_finite() or not longitude.is_finite() or not -90 <= latitude <= 90 or not -180 <= longitude <= 180:
                fail(400, 'Invalid coordinates')
        except (KeyError, InvalidOperation, TypeError, ValueError): fail(400, 'Invalid coordinates')
        if type(payload.get('default', False)) is not bool: fail(400, 'Invalid default flag')
        identifier = str(UUID(str(address_id))) if address_id else str(uuid4())
        before = self.storage.get('ventas_digitales.cliente_direcciones', {'id': identifier}) if address_id else None
        if address_id and (before is None or before['cliente_id'] != customer): fail(404, 'Address not found')
        if before is not None and (type(payload.get('version')) is not int or payload['version'] != before['version']):
            fail(409, 'Address changed')
        # A per-customer lock record serializes even concurrent first default addresses.
        book_key = {'cliente_id': customer}
        book = self.storage.get('runtime.address_books', book_key)
        mutations = [Mutation('runtime.address_books', book_key, book,
                              {**self.scoped_key(customer), 'version': (book or {}).get('version', 0) + 1})]
        if payload.get('default'):
            for other in self.storage.query('ventas_digitales.cliente_direcciones'):
                if other['cliente_id'] == customer and other['id'] != identifier and other['predeterminada']:
                    mutations.append(Mutation('ventas_digitales.cliente_direcciones', {'id': other['id']}, other, {**other, 'predeterminada': False}))
        version = before['version'] + 1 if before else 1
        after = {**(before or {}), **self.scoped_key(customer), **fields, 'id': identifier, 'latitud': latitude, 'longitud': longitude,
                 'predeterminada': payload.get('default', False), 'version': version,
                 'creado_en': before['creado_en'] if before else self.now(), 'actualizado_en': self.now()}
        mutations.extend([Mutation('ventas_digitales.cliente_direcciones', {'id': identifier}, before, after),
                          self.audit(actor, 'direccion', identifier, 'storefront.customer.address.save')])
        self.commit(mutations)
        return {'id': identifier, 'version': version}

    def report_customer_payment(self, claims, domain, order_id, version, reference, bank, key):
        actor, customer = self.context(claims, domain)
        reference, bank, key = text(reference, 1, 80), text(bank, 0, 120), text(key, 1, 100)
        if type(version) is not int or version < 1: fail(400, 'Invalid order version')
        identifier = str(UUID(str(order_id)))
        order = self.storage.get('operaciones.pedidos', {'id': identifier})
        if order is None or order['cliente_id'] != customer: fail(404, 'Order not found')
        report_key = {'tenant_id': self.storage.scope.tenant_id, 'empresa_id': self.storage.scope.company_id, 'pedido_id': identifier}
        before = self.storage.get('ventas_digitales.cliente_pago_reportes', report_key)
        # Stored request values make retries exact independently of JSON serialization.
        fingerprint = hashlib.sha256(json.dumps([version, reference, bank], ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()
        if before:
            if before['actor_id'] != actor or before['idempotency_key'] != key or before['fingerprint'] != fingerprint:
                fail(409, 'Payment report already registered')
            return self.customer_read(claims, domain, 'orders', identifier, 1)
        if order['version'] != version: fail(409, 'Order changed')
        payment = order['pago_snapshot']
        if (order['estado'] != 'PENDING' or payment.get('status') not in ['PENDING_PAYMENT', 'PENDING_VERIFICATION']
                or payment.get('method') not in ['transfer', 'bank_transfer', 'mobile', 'mobile_payment', 'custom'] or payment.get('reference')):
            fail(409, 'Pending unreported manual payment required')
        reference_key = {'tenant_id': self.storage.scope.tenant_id, 'empresa_id': self.storage.scope.company_id, 'referencia': reference}
        if self.storage.get('administracion.referencias_pago_reportadas', reference_key) is not None: fail(409, 'Reference already reported')
        after = {**order, 'version': version + 1, 'actualizado_en': self.now(),
                 'pago_snapshot': {**deepcopy(payment), 'reference': reference, 'customerBank': bank or None,
                                  'customerReportStatus': 'REPORTED', 'reported_at': self.now(), 'status': 'PENDING_VERIFICATION'}}
        self.commit([Mutation('operaciones.pedidos', {'id': identifier}, order, after),
                     Mutation('administracion.referencias_pago_reportadas', reference_key, None, {**reference_key, 'pedido_id': identifier, 'creado_en': self.now()}),
                     Mutation('ventas_digitales.cliente_pago_reportes', report_key, None,
                              {**report_key, 'actor_id': actor, 'idempotency_key': key, 'fingerprint': fingerprint, 'creado_en': self.now()}),
                     self.audit(actor, 'pedido', identifier, 'digital_sales.storefront.payment.report')])
        return self.customer_read(claims, domain, 'orders', identifier, 1)
