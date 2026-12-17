"""Standard cancellation and pickup commands; no route or refund impersonation."""
from copy import deepcopy
from datetime import datetime, timezone
from uuid import UUID, uuid4

from standard_serverless import Mutation, StorageConflict
from standard_serverless.commands import Command
from standard_serverless.inventory import ReservationPlanner
from tenant_security.http import HttpError
from .dynamo_confirmation import OrderConfirmationService


class OrderFulfillmentService(OrderConfirmationService):
    def scope_key(self, **values):
        return {'tenant_id': self.storage.scope.tenant_id, 'empresa_id': self.storage.scope.company_id, **values}

    def event(self, current, status, reason, detail, stamp):
        identifier = str(uuid4())
        return Mutation('operaciones.pedido_eventos', {'id': identifier}, None,
            {**self.scope_key(), 'id': identifier, 'pedido_id': current['id'], 'estado_anterior': current['estado'],
             'estado_nuevo': status, 'motivo': reason, 'detalle': detail, 'actor_id': self.context.actor_id,
             'correlation_id': self.context.correlation_id, 'creado_en': stamp})

    def reservation(self, current):
        reference = current['reserva_inventario_ref']
        found = [row for row in self.storage.query('catalogo.reservas_inventario')
                 if row['id'] == reference or row.get('referencia_externa') == reference]
        if len(found) != 1 or found[0]['nodo_id'] != current['sucursal_id']:
            raise StorageConflict('Order reservation not found at its node')
        return found[0]

    def cancel(self, company, identifier, payload, idempotency_key):
        current = self.order(company, identifier)
        reason, detail = self.validate(payload.get('version'), payload.get('reason'), payload.get('detail'), review=False)
        self.without_finance()
        command = Command(self.storage, self.context.actor_id, 'operations.orders.cancel', idempotency_key,
                          {'order': current['id'], 'version': payload['version'], 'reason': reason, 'detail': detail})
        replay, result = command.replay()
        if replay:
            return result
        if current['estado'] == 'CANCELLED':
            return current
        if current['version'] != payload['version']:
            raise StorageConflict('Stale order version')
        if current['estado'] not in ('PENDING', 'CONFIRMED', 'PREPARING', 'READY'):
            raise StorageConflict('Order cannot be cancelled before physical return')
        failed = any(row['pedido_id'] == current['id'] and row['motivo'] == 'DELIVERY_FAILED'
                     and row['estado_anterior'] == 'OUT_FOR_DELIVERY' and row['estado_nuevo'] == 'READY'
                     for row in self.storage.query('operaciones.pedido_eventos'))
        if failed or reason == 'FAILED_DELIVERY_RETURN_RECEIVED':
            raise StorageConflict('Use the physical failed-delivery receipt command')
        if current['pago_snapshot'].get('method') in ('stripe', 'paypal'):
            raise HttpError(409, 'Provider cancellation and refund workflow required', code='provider_workflow_required')
        if any(row['pedido_id'] == current['id'] for row in self.storage.query('administracion.ventas_origen')):
            raise HttpError(409, 'Linked Finance sale requires coordinated cancellation', code='finance_required')
        reservation = self.reservation(current)
        node = reservation['nodo_id']
        self.context.require('erp.catalog', 'catalog.inventory.reserve', node)
        lines = [row for row in self.storage.query('catalogo.reserva_inventario_lineas') if row['reserva_id'] == reservation['id']]
        if not lines or any(row['nodo_id'] != node for row in lines):
            raise StorageConflict('Invalid reservation lines')
        quantities = [(row['producto_id'], row['cantidad']) for row in lines]
        planner = ReservationPlanner(self.storage)
        if reservation['estado'] == 'ACTIVE':
            stock, status, field, kind = planner.finish(node, quantities, commit=False), 'RELEASED', 'reservado', 'RELEASE'
        elif reservation['estado'] == 'COMMITTED' and current['estado'] == 'READY':
            stock, status, field, kind = planner.restock(node, quantities), 'REVERSED', 'existencia', 'RESTOCK'
        else:
            raise StorageConflict('Inventory state prevents cancellation')
        stamp = datetime.now(timezone.utc).isoformat()
        updated = {**current, 'estado': 'CANCELLED', 'ruta_ref': None,
                   'version': current['version'] + 1, 'actualizado_en': stamp}
        changes = [*stock, Mutation('operaciones.pedidos', {'id': current['id']}, current, updated),
                   Mutation('catalogo.reservas_inventario', {'id': reservation['id']}, reservation,
                            {**reservation, 'estado': status, 'actualizado_en': stamp}),
                   self.event(current, 'CANCELLED', reason, detail, stamp),
                   self.context.audit('pedido', current['id'], 'operations.orders.cancel')]
        key = self.scope_key(pedido_id=current['id'])
        prep = self.storage.get('operaciones.preparaciones', key)
        if prep is not None:
            expected = {'PREPARING': 'IN_PROGRESS', 'READY': 'COMPLETED'}.get(current['estado'])
            if expected is not None and prep['estado'] != expected:
                raise StorageConflict('Preparation state prevents cancellation')
            changes.append(Mutation('operaciones.preparaciones', key, prep,
                                    {**prep, 'estado': 'CANCELLED', 'version': prep['version'] + 1}))
        else:
            changes.append(Mutation('operaciones.preparaciones', key, None, None))
        for row in lines:
            primary = {name: row[name] for name in ('tenant_id', 'empresa_id', 'reserva_id', 'producto_id')}
            changes.append(Mutation('catalogo.reserva_inventario_lineas', primary, row, row))
        for change in stock:
            change.after.update(actualizado_por=self.context.actor_id, actualizado_en=stamp)
            movement = str(uuid4())
            changes.append(Mutation('catalogo.movimientos_inventario', {'id': movement}, None,
                {**self.scope_key(), 'id': movement, 'nodo_id': node, 'producto_id': change.key['producto_id'],
                 'tipo': kind, 'cantidad': change.after[field] - change.before[field],
                 'anterior': change.before[field], 'nuevo': change.after[field], 'motivo': reason,
                 'referencia': reservation['id'], 'actor_id': self.context.actor_id,
                 'correlation_id': self.context.correlation_id, 'creado_en': stamp}))
        result = {'order': deepcopy(updated), 'inventory': {'reservation_ref': reservation['id'], 'status': status}, 'sale': None}
        changes.append(command.mutation(current['id'], result))
        self.context.transact(changes)
        return result

    def pickup(self, company, identifier, version, evidence, idempotency_key):
        if str(UUID(str(company))) != self.storage.scope.company_id:
            raise PermissionError('Company differs from binding')
        # Pickup uses Ecommerce's capability, as the canonical SQL command does.
        self.context.require('digital_sales.ecommerce', 'operations.orders.write')
        current = self.storage.get('operaciones.pedidos', {'id': str(UUID(str(identifier)))})
        if current is None:
            raise HttpError(404, 'Order not found', code='not_found')
        self.context.require('digital_sales.ecommerce', 'operations.orders.write', current['sucursal_id'])
        self.validate(version, 'PICKUP_COLLECTED', None, review=False)
        if not isinstance(evidence, dict) or not isinstance(evidence.get('received_by'), str) or not 2 <= len(evidence['received_by'].strip()) <= 120:
            raise HttpError(400, 'Pickup recipient evidence required', code='invalid_request')
        command = Command(self.storage, self.context.actor_id, 'operations.orders.pickup.complete', idempotency_key,
                          {'order': current['id'], 'version': version, 'evidence': evidence})
        replay, result = command.replay()
        if replay:
            return result
        if current['version'] != version:
            raise StorageConflict('Stale order version')
        if current['estado'] != 'READY' or current.get('ruta_ref') is not None or (current.get('metodo_entrega_snapshot') or {}).get('type') != 'PICKUP':
            raise StorageConflict('Order is not ready for pickup')
        reservation = self.reservation(current)
        if reservation['estado'] != 'COMMITTED':
            raise StorageConflict('Prepared stock required')
        stamp = datetime.now(timezone.utc).isoformat()
        updated = {**current, 'estado': 'DELIVERED', 'version': current['version'] + 1, 'actualizado_en': stamp,
                   'entrega_snapshot': {**current['entrega_snapshot'], 'pickupEvidence': deepcopy(evidence)}}
        self.context.transact([Mutation('operaciones.pedidos', {'id': current['id']}, current, updated),
            Mutation('catalogo.reservas_inventario', {'id': reservation['id']}, reservation, reservation),
            self.event(current, 'DELIVERED', 'PICKUP_COLLECTED', 'Retirado por ' + evidence['received_by'], stamp),
            self.context.audit('pedido', current['id'], 'operations.orders.pickup.complete'),
            command.mutation(current['id'], updated)])
        return deepcopy(updated)
