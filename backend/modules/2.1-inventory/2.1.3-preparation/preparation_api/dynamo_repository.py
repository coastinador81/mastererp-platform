"""Standard preparation candidate; checklist, order and stock share one transaction.

Requires AdminContext with canonical control-plane authorization. Not selected by
the HTTP handler until the complete company data-plane binding is certified.
"""
from datetime import datetime, timezone
from collections import defaultdict
from decimal import Decimal
from uuid import UUID, uuid4

from standard_serverless import Mutation, StorageConflict
from standard_serverless.inventory import ReservationPlanner
from standard_serverless.timestamps import parse_instant
from tenant_security.http import HttpError


class DynamoPreparationRepository:
    def __init__(self, context):
        self.context, self.storage = context, context.storage

    def authorize(self, company, node=None, *, write=False):
        if str(UUID(str(company))) != self.storage.scope.company_id:
            raise PermissionError('Company differs from binding')
        self.context.require('erp.operations', 'operations.preparation.write' if write
                             else 'operations.preparation.read', node)

    def key(self, order, **extra):
        return {'tenant_id': self.storage.scope.tenant_id,
                'empresa_id': self.storage.scope.company_id,
                'pedido_id': str(UUID(str(order))), **extra}

    @staticmethod
    def version(current, expected):
        if type(expected) is not int or expected < 1:
            raise HttpError(400, 'Positive integer version required', code='invalid_request')
        if current['version'] != expected:
            raise StorageConflict('Stale version')

    def required(self, table, key):
        row = self.storage.get(table, key)
        if row is None:
            raise HttpError(404, 'Preparation resource not found', code='not_found')
        return row

    def lines(self, table, order):
        return [row for row in self.storage.query(table) if row['pedido_id'] == order]

    def view(self, prep):
        positions = {row['id']: row['posicion'] for row in
                     self.lines('operaciones.pedido_lineas', prep['pedido_id'])}
        lines = self.lines('operaciones.preparacion_lineas', prep['pedido_id'])
        lines.sort(key=lambda row: positions[row['linea_id']])
        return {'order_id': prep['pedido_id'], 'node_id': prep['nodo_id'],
                'status': prep['estado'], 'version': int(prep['version']),
                'started_at': prep['iniciado_en'], 'completed_at': prep.get('completado_en'),
                'items': [{'line_id': row['linea_id'], 'status': row['estado'],
                           'reason': row.get('motivo'), 'version': int(row['version'])} for row in lines]}

    def get(self, company, order):
        self.authorize(company)
        prep = self.required('operaciones.preparaciones', self.key(order))
        self.authorize(company, prep['nodo_id'])
        return self.view(prep)

    def list(self, company, status=None, query=None, limit=50, offset=0):
        self.authorize(company)
        if (type(limit) is not int or not 1 <= limit <= 100 or type(offset) is not int or offset < 0
                or query is not None and (not isinstance(query, str) or len(query) > 120)):
            raise HttpError(400, 'Invalid pagination or search', code='invalid_request')
        query = (query or '').strip().casefold()
        orders = {row['id']: row for row in self.storage.query('operaciones.pedidos')}
        rows = []
        for prep in self.storage.query('operaciones.preparaciones'):
            order = orders.get(prep['pedido_id'])
            if order is None or status is not None and prep['estado'] != status:
                continue
            if query and query not in order['numero'].casefold() and query not in order['cliente_snapshot'].get('name', '').casefold():
                continue
            if self.context.permission_check(self.context.actor_id, self.storage.scope.tenant_id,
                    self.storage.scope.company_id, 'erp.operations', 'operations.preparation.read', prep['nodo_id']) is True:
                rows.append(prep)
        rows.sort(key=lambda row: row['pedido_id'])
        rows.sort(key=lambda row: parse_instant(row['iniciado_en']), reverse=True)
        items = [self.view(row) for row in rows[offset:offset + limit]]
        next_offset = offset + len(items)
        return {'items': items, 'total': len(rows), 'next_offset': next_offset if next_offset < len(rows) else None}

    def event(self, order, old, new, reason, stamp):
        identifier = str(uuid4())
        return Mutation('operaciones.pedido_eventos', {'id': identifier}, None,
                        {**self.key(order), 'id': identifier, 'estado_anterior': old,
                         'estado_nuevo': new, 'motivo': reason, 'detalle': None,
                         'actor_id': self.context.actor_id, 'correlation_id': self.context.correlation_id,
                         'creado_en': stamp})

    def start(self, company, order, payload):
        order, node = str(UUID(str(order))), str(UUID(str(payload['node_id'])))
        self.authorize(company, node, write=True)
        current = self.required('operaciones.pedidos', {'id': order})
        self.version(current, payload['order_version'])
        if current['sucursal_id'] != node:
            raise StorageConflict('Preparation node differs from order')
        if current['estado'] not in ('CONFIRMED', 'PREPARING'):
            raise StorageConflict('Order not confirmed')
        if self.storage.get('operaciones.preparaciones', self.key(order)) is not None:
            raise StorageConflict('Preparation already started')
        lines = self.lines('operaciones.pedido_lineas', order)
        if not lines:
            raise StorageConflict('Order has no lines')
        stamp = datetime.now(timezone.utc).isoformat()
        prep = {**self.key(order), 'nodo_id': node, 'estado': 'IN_PROGRESS',
                'iniciado_por': self.context.actor_id, 'iniciado_en': stamp,
                'completado_en': None, 'version': 1}
        changes = [Mutation('operaciones.preparaciones', self.key(order), None, prep)]
        for line in lines:
            key = self.key(order, linea_id=line['id'])
            changes.extend([Mutation('operaciones.preparacion_lineas', key, None,
                                     {**key, 'estado': 'PENDING', 'motivo': None,
                                      'actualizado_por': None, 'actualizado_en': stamp, 'version': 1}),
                            Mutation('operaciones.pedido_lineas', {'id': line['id']}, line, line)])
        after = current
        if current['estado'] == 'CONFIRMED':
            after = {**current, 'estado': 'PREPARING', 'version': current['version'] + 1,
                     'actualizado_en': stamp}
            changes.append(self.event(order, 'CONFIRMED', 'PREPARING', 'PREPARATION_STARTED', stamp))
        changes.extend([Mutation('operaciones.pedidos', {'id': order}, current, after),
                        self.context.audit('preparacion', order, 'operations.preparation.start')])
        self.context.transact(changes)
        return self.view(prep)

    def item(self, company, order, line, payload):
        self.authorize(company, write=True)
        key = self.key(order)
        prep = self.required('operaciones.preparaciones', key)
        self.authorize(company, prep['nodo_id'], write=True)
        status, reason = payload['status'], payload.get('reason')
        if reason is not None and (not isinstance(reason, str) or len(reason) > 500):
            raise HttpError(400, 'Invalid reason', code='invalid_request')
        reason = (reason or '').strip() or None
        if status not in ('PENDING', 'DONE') or prep['estado'] != 'IN_PROGRESS':
            raise StorageConflict('Invalid preparation state')
        if status == 'PENDING' and not reason:
            raise HttpError(400, 'Reason required', code='invalid_request')
        line_key = {**key, 'linea_id': str(UUID(str(line)))}
        before = self.required('operaciones.preparacion_lineas', line_key)
        self.version(before, payload['version'])
        after = {**before, 'estado': status, 'motivo': reason, 'version': before['version'] + 1,
                 'actualizado_por': self.context.actor_id,
                 'actualizado_en': datetime.now(timezone.utc).isoformat()}
        updated = {**prep, 'version': prep['version'] + 1}
        self.context.transact([Mutation('operaciones.preparacion_lineas', line_key, before, after),
                               Mutation('operaciones.preparaciones', key, prep, updated),
                               self.context.audit('preparacion', key['pedido_id'], 'operations.preparation.item.update')])
        return self.view(updated)

    def complete(self, company, order, payload):
        self.authorize(company, write=True)
        key = self.key(order)
        order = key['pedido_id']
        prep = self.required('operaciones.preparaciones', key)
        self.authorize(company, prep['nodo_id'], write=True)
        self.version(prep, payload['version'])
        current = self.required('operaciones.pedidos', {'id': order})
        if prep['estado'] != 'IN_PROGRESS' or current['estado'] != 'PREPARING':
            raise StorageConflict('Order not preparing')
        if prep['nodo_id'] != current['sucursal_id']:
            raise StorageConflict('Preparation node differs from order')
        lines = self.lines('operaciones.preparacion_lineas', order)
        order_lines = self.lines('operaciones.pedido_lineas', order)
        expected = {row['id'] for row in order_lines}
        if not lines or {row['linea_id'] for row in lines} != expected or any(row['estado'] != 'DONE' for row in lines):
            raise StorageConflict('Items pending or checklist differs from order')
        reservation_id = str(UUID(str(current['reserva_inventario_ref'])))
        reservation = self.required('catalogo.reservas_inventario', {'id': reservation_id})
        if reservation['estado'] != 'ACTIVE' or reservation['nodo_id'] != prep['nodo_id']:
            raise StorageConflict('Reservation not active at order node')
        reserved = [row for row in self.storage.query('catalogo.reserva_inventario_lineas')
                    if row['reserva_id'] == reservation_id]
        quantities = defaultdict(Decimal)
        for row in order_lines:
            quantities[row['producto_id']] += row['cantidad']
        if dict(quantities) != {row['producto_id']: row['cantidad'] for row in reserved}:
            raise StorageConflict('Reservation quantities differ from order')
        stock = ReservationPlanner(self.storage).finish(prep['nodo_id'],
                 [(row['producto_id'], row['cantidad']) for row in reserved], commit=True)
        stamp = datetime.now(timezone.utc).isoformat()
        updated = {**prep, 'estado': 'COMPLETED', 'version': prep['version'] + 1, 'completado_en': stamp}
        changes = [*stock, Mutation('operaciones.preparaciones', key, prep, updated),
                   Mutation('operaciones.pedidos', {'id': order}, current,
                            {**current, 'estado': 'READY', 'version': current['version'] + 1, 'actualizado_en': stamp}),
                   Mutation('catalogo.reservas_inventario', {'id': reservation_id}, reservation,
                            {**reservation, 'estado': 'COMMITTED', 'actualizado_en': stamp}),
                   self.event(order, 'PREPARING', 'READY', 'PREPARATION_COMPLETED', stamp),
                   self.context.audit('preparacion', order, 'operations.preparation.complete')]
        for row in lines:
            changes.append(Mutation('operaciones.preparacion_lineas', self.key(order, linea_id=row['linea_id']), row, row))
        for row in order_lines:
            changes.append(Mutation('operaciones.pedido_lineas', {'id': row['id']}, row, row))
        for row in reserved:
            primary = {name: row[name] for name in ('tenant_id', 'empresa_id', 'reserva_id', 'producto_id')}
            changes.append(Mutation('catalogo.reserva_inventario_lineas', primary, row, row))
        for change in stock:
            change.after.update(actualizado_por=self.context.actor_id, actualizado_en=stamp)
            identifier = str(uuid4())
            quantity = change.before['existencia'] - change.after['existencia']
            changes.append(Mutation('catalogo.movimientos_inventario', {'id': identifier}, None,
                {'id': identifier, 'tenant_id': self.storage.scope.tenant_id, 'empresa_id': company,
                 'nodo_id': prep['nodo_id'], 'producto_id': change.key['producto_id'], 'tipo': 'COMMIT',
                 'cantidad': -quantity, 'anterior': change.before['existencia'], 'nuevo': change.after['existencia'],
                 'motivo': 'PREPARATION_COMPLETED', 'referencia': reservation_id,
                 'actor_id': self.context.actor_id, 'correlation_id': self.context.correlation_id, 'creado_en': stamp}))
        self.context.transact(changes)
        return self.view(updated)
