"""Partial physical receipts after failed delivery, including damaged/lost units.

Only sellable units are restocked. Closing a paid order keeps payment evidence;
it does not claim that a provider refund has happened.
"""
from copy import deepcopy
from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID, uuid4

from standard_serverless import Mutation, StorageConflict
from standard_serverless.commands import Command
from standard_serverless.inventory import ReservationPlanner
from tenant_security.http import HttpError
from .dynamo_fulfillment import OrderFulfillmentService


class FailedDeliveryReceiptService(OrderFulfillmentService):
    def receive(self, company, identifier, payload, key):
        current = self.order(company, identifier)
        self.without_finance()
        node = current['sucursal_id']
        self.context.require('erp.catalog', 'catalog.inventory.returns.receive', node)
        version, detail = payload.get('version'), payload.get('detail')
        items = payload.get('return_items')
        if (type(version) is not int or version < 1 or not isinstance(detail, str)
                or not 3 <= len(detail.strip()) <= 500 or not isinstance(items, list) or not 1 <= len(items) <= 100):
            raise HttpError(400, 'Invalid physical return receipt', code='invalid_request')
        command = Command(self.storage, self.context.actor_id, 'operations.orders.failed_delivery.receive', key,
                          {'order': identifier, 'version': version, 'items': items, 'detail': detail.strip()})
        replay, result = command.replay()
        if replay:
            return result
        if current['version'] != version:
            raise StorageConflict('Stale order version')
        failed = any(row['pedido_id'] == current['id'] and row['motivo'] == 'DELIVERY_FAILED'
                     and row['estado_anterior'] == 'OUT_FOR_DELIVERY' and row['estado_nuevo'] == 'READY'
                     for row in self.storage.query('operaciones.pedido_eventos'))
        if current['estado'] != 'READY' or current.get('ruta_ref') or not failed:
            raise StorageConflict('Failed delivery must be READY and off route')
        reservation = self.reservation(current)
        if reservation['estado'] != 'COMMITTED':
            raise StorageConflict('Committed stock at the original node is required')
        lines = [row for row in self.storage.query('catalogo.reserva_inventario_lineas')
                 if row['reserva_id'] == reservation['id']]
        if not lines or any(row['nodo_id'] != node for row in lines):
            raise StorageConflict('Reservation lines differ from physical node')
        remaining = {row['producto_id']: row['cantidad'] for row in lines}
        for receipt in self.storage.query('operaciones.recepciones_entrega_fallida'):
            if receipt['pedido_id'] != current['id']:
                continue
            for item in receipt['partidas']:
                product = item['product_id']
                if product not in remaining:
                    raise StorageConflict('Physical receipt refers to an unknown reservation product')
                remaining[product] -= sum(item[field] for field in ('sellable', 'damaged', 'lost'))
        if any(value < 0 for value in remaining.values()):
            raise StorageConflict('Stored receipts exceed reserved quantities')
        normalized, seen = [], set()
        for item in items:
            if not isinstance(item, dict) or not {'product_id', 'sellable', 'damaged', 'lost'} <= item.keys():
                raise HttpError(400, 'Invalid receipt line', code='invalid_request')
            product = str(UUID(str(item['product_id'])))
            amounts = []
            for field in ('sellable', 'damaged', 'lost'):
                value = item[field]
                if type(value) not in (int, Decimal):
                    raise HttpError(400, 'Exact quantities required', code='invalid_request')
                value = Decimal(value)
                if not value.is_finite() or value < 0 or value.as_tuple().exponent < -6:
                    raise HttpError(400, 'Invalid receipt quantity', code='invalid_request')
                amounts.append(value)
            quantity = sum(amounts)
            if product in seen or product not in remaining or quantity <= 0 or quantity > remaining[product]:
                raise StorageConflict('Receipt exceeds remaining physical quantities')
            seen.add(product)
            remaining[product] -= quantity
            normalized.append({'product_id': product, **dict(zip(('sellable', 'damaged', 'lost'), amounts))})
        identifier, stamp = str(uuid4()), datetime.now(timezone.utc).isoformat()
        receipt = {**self.scope_key(), 'id': identifier, 'pedido_id': current['id'], 'nodo_id': node,
            'actor_id': self.context.actor_id, 'idempotency_key': key, 'version_pedido': version,
            'partidas': normalized, 'evidencia': detail.strip(), 'correlation_id': self.context.correlation_id,
            'creado_en': stamp}
        sellable = [(item['product_id'], item['sellable']) for item in normalized if item['sellable'] > 0]
        stock = ReservationPlanner(self.storage).restock(node, sellable) if sellable else []
        complete = not any(remaining.values())
        target = 'CANCELLED' if complete else 'READY'
        updated = {**current, 'estado': target, 'ruta_ref': None, 'version': version + 1, 'actualizado_en': stamp}
        changes = [Mutation('operaciones.recepciones_entrega_fallida', {'id': identifier}, None, receipt),
            Mutation('operaciones.pedidos', {'id': current['id']}, current, updated),
            Mutation('catalogo.reservas_inventario', {'id': reservation['id']}, reservation,
                     {**reservation, 'estado': 'REVERSED', 'actualizado_en': stamp} if complete else reservation),
            self.event(current, target, 'FAILED_DELIVERY_RETURN_RECEIVED' if complete else 'FAILED_DELIVERY_PARTIAL_RETURN',
                       detail.strip(), stamp)]
        for line in lines:
            primary = {field: line[field] for field in ('tenant_id', 'empresa_id', 'reserva_id', 'producto_id')}
            changes.append(Mutation('catalogo.reserva_inventario_lineas', primary, line, line))
        for change in stock:
            change.after.update(actualizado_por=self.context.actor_id, actualizado_en=stamp)
            movement = str(uuid4())
            changes.extend([change, Mutation('catalogo.movimientos_inventario', {'id': movement}, None,
                {**self.scope_key(), 'id': movement, 'nodo_id': node, 'producto_id': change.key['producto_id'],
                 'tipo': 'RESTOCK', 'cantidad': change.after['existencia'] - change.before['existencia'],
                 'anterior': change.before['existencia'], 'nuevo': change.after['existencia'],
                 'motivo': 'FAILED_DELIVERY_RETURN_RECEIVED', 'referencia': identifier,
                 'actor_id': self.context.actor_id, 'correlation_id': self.context.correlation_id, 'creado_en': stamp})])
        if complete:
            prep_key = self.scope_key(pedido_id=current['id'])
            prep = self.storage.get('operaciones.preparaciones', prep_key)
            if prep is not None and prep['estado'] != 'COMPLETED':
                raise StorageConflict('Preparation state prevents physical closure')
            changes.append(Mutation('operaciones.preparaciones', prep_key, prep,
                {**prep, 'estado': 'CANCELLED', 'version': prep['version'] + 1} if prep else None))
        audit = self.context.audit('pedido', current['id'], 'operations.orders.failed_delivery.receive')
        audit.after['metadata'] = {'physical_receipt': identifier, 'complete': complete,
            'refund_review': complete and (current['pago_snapshot'].get('status') in ('VALIDATED', 'PAID')
                                           or bool(current['pago_snapshot'].get('paid_at')))}
        result = deepcopy(updated)
        changes.extend([audit, command.mutation(current['id'], result)])
        self.context.transact(changes)
        return result
