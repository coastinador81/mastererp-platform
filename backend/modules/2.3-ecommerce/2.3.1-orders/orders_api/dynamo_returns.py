"""Standard return commands. Orders owns cases; stock only receives sellable units.

An internal version book serializes allocation across return cases for an order.
Financial settlement remains owned by Finance and cannot accept free-text proof.
"""
from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from uuid import UUID, uuid4

from standard_serverless import Mutation, StorageConflict
from standard_serverless.commands import Command
from standard_serverless.inventory import ReservationPlanner
from tenant_security.http import HttpError


def quantity(value, *, zero=False):
    if isinstance(value, bool) or not isinstance(value, (int, float, str, Decimal)):
        raise HttpError(400, 'Invalid quantity', code='invalid_request')
    try:
        number = Decimal(str(value))
    except InvalidOperation:
        raise HttpError(400, 'Invalid quantity', code='invalid_request') from None
    if not number.is_finite() or number < 0 or (not zero and number == 0) or number >= Decimal('1e18') or number.as_tuple().exponent < -6:
        raise HttpError(400, 'Invalid quantity', code='invalid_request')
    return number


class OrderReturnService:
    def __init__(self, context):
        self.context, self.storage = context, context.storage

    def authorize(self, company, permission, *, node=None, inventory=False):
        if str(UUID(str(company))) != self.storage.scope.company_id:
            raise PermissionError('Company differs from binding')
        self.context.require('erp.catalog' if inventory else 'erp.operations', permission, node)

    def scope(self, **fields):
        return {'tenant_id': self.storage.scope.tenant_id, 'empresa_id': self.storage.scope.company_id, **fields}

    def required(self, table, identifier):
        row = self.storage.get(table, {'id': str(UUID(str(identifier)))})
        if row is None:
            raise HttpError(404, 'Return resource not found', code='not_found')
        return row

    @staticmethod
    def detail(value):
        if not isinstance(value, str) or not 3 <= len(value.strip()) <= 500:
            raise HttpError(400, 'Return evidence required', code='invalid_request')
        return value.strip()

    @staticmethod
    def version(row, expected):
        if type(expected) is not int or expected < 1:
            raise HttpError(400, 'Positive integer version required', code='invalid_request')
        if row['version'] != expected:
            raise StorageConflict('Stale return version')

    def book(self, order):
        key = {'order_id': order}
        before = self.storage.get('runtime.return_books', key)
        return Mutation('runtime.return_books', key, before,
                        {**self.scope(), **key, 'version': (before or {}).get('version', 0) + 1})

    def remaining(self, order):
        cases = {row['id']: row for row in self.storage.query('operaciones.devoluciones_pedido')
                 if row['pedido_id'] == order and row['estado'] in ('AUTHORIZED', 'RECEIVED', 'COMPLETED')}
        used = defaultdict(Decimal)
        for row in self.storage.query('operaciones.devolucion_pedido_lineas'):
            if row['devolucion_id'] in cases:
                used[row['pedido_linea_id']] += row['cantidad_autorizada']
        return {row['id']: (row, row['cantidad'] - used[row['id']])
                for row in self.storage.query('operaciones.pedido_lineas') if row['pedido_id'] == order}

    def lines(self, case):
        return [row for row in self.storage.query('operaciones.devolucion_pedido_lineas') if row['devolucion_id'] == case]

    def read(self, company, order_id, case_id=None):
        self.authorize(company, 'operations.returns.read')
        order = self.required('operaciones.pedidos', order_id)
        cases = [row for row in self.storage.query('operaciones.devoluciones_pedido')
                 if row['pedido_id'] == order['id'] and (case_id is None or row['id'] == str(UUID(str(case_id))))]
        if case_id is not None and not cases:
            raise HttpError(404, 'Return not found', code='not_found')
        cases.sort(key=lambda row: (row['solicitado_en'], row['id']), reverse=True)
        positions = {row['id']: row['posicion'] for row in self.storage.query('operaciones.pedido_lineas') if row['pedido_id'] == order['id']}
        events = self.storage.query('operaciones.devolucion_pedido_eventos')
        result = []
        for case in cases:
            lines = sorted(self.lines(case['id']), key=lambda row: positions[row['pedido_linea_id']])
            history = sorted((row for row in events if row['devolucion_id'] == case['id']), key=lambda row: (row['creado_en'], row['id']))
            result.append({'id': case['id'], 'number': case['numero'], 'order_id': order['id'], 'status': case['estado'],
                'reason': case['motivo'], 'version': int(case['version']), 'receiving_node_id': case.get('nodo_recepcion_id'),
                'refund_reference': case.get('referencia_reembolso'), 'credit_note_reference': case.get('referencia_nota_credito'),
                **{target: case.get(source) for target, source in [('requested_by', 'solicitado_por'), ('requested_at', 'solicitado_en'),
                    ('authorized_by', 'autorizado_por'), ('authorized_at', 'autorizado_en'), ('received_by', 'recibido_por'),
                    ('received_at', 'recibido_en'), ('completed_by', 'completado_por'), ('completed_at', 'completado_en')]},
                'items': [{'id': row['id'], 'order_item_id': row['pedido_linea_id'], 'requested_quantity': row['cantidad_solicitada'],
                    'authorized_quantity': row.get('cantidad_autorizada'), 'received_quantity': row.get('cantidad_recibida'),
                    'restocked_quantity': row.get('cantidad_reintegrada'), 'condition': row.get('condicion')} for row in lines],
                'history': [{'id': row['id'], 'status': row['estado'], 'detail': row.get('detalle'),
                             'actor_id': row['actor_id'], 'created_at': row['creado_en']} for row in history] or None})
        return result[0] if case_id is not None else result

    def history(self, identifier, state, detail, stamp):
        event = str(uuid4())
        return Mutation('operaciones.devolucion_pedido_eventos', {'id': event}, None,
            {**self.scope(), 'id': event, 'devolucion_id': identifier, 'estado': state, 'detalle': detail,
             'actor_id': self.context.actor_id, 'correlation_id': self.context.correlation_id, 'creado_en': stamp})

    def request(self, company, order_id, items, reason, idempotency_key):
        self.authorize(company, 'operations.returns.write')
        reason = self.detail(reason)
        order = self.required('operaciones.pedidos', order_id)
        self.authorize(company, 'operations.returns.write', node=order['sucursal_id'])
        if not isinstance(items, list) or not 1 <= len(items) <= 100:
            raise HttpError(400, 'Return items required', code='invalid_request')
        normalized, seen = [], set()
        for item in items:
            if not isinstance(item, dict) or not {'order_item_id', 'quantity'} <= item.keys():
                raise HttpError(400, 'Invalid return item', code='invalid_request')
            identifier = str(UUID(str(item['order_item_id'])))
            if identifier in seen:
                raise StorageConflict('Duplicate return item')
            seen.add(identifier)
            normalized.append({'order_item_id': identifier, 'quantity': quantity(item['quantity'])})
        command = Command(self.storage, self.context.actor_id, 'operations.returns.request', idempotency_key,
                          {'order': order['id'], 'items': normalized, 'reason': reason}, key_limit=128)
        replay, result = command.replay()
        if replay:
            return result
        if order['estado'] != 'DELIVERED':
            raise StorageConflict('Delivered order required')
        book = self.book(order['id'])
        remaining = self.remaining(order['id'])
        if any(item['order_item_id'] not in remaining or item['quantity'] > remaining[item['order_item_id']][1] for item in normalized):
            raise StorageConflict('Return exceeds available order quantity')
        identifier, stamp = str(uuid4()), datetime.now(timezone.utc).isoformat()
        case = {**self.scope(), 'id': identifier, 'pedido_id': order['id'],
                'numero': 'DEV-' + identifier.replace('-', '')[:10].upper(), 'estado': 'REQUESTED',
                'motivo': reason, 'solicitado_por': self.context.actor_id, 'solicitado_en': stamp,
                'idempotency_key': idempotency_key, 'version': 1, 'nodo_recepcion_id': None,
                'referencia_reembolso': None, 'referencia_nota_credito': None,
                'autorizado_por': None, 'autorizado_en': None, 'recibido_por': None, 'recibido_en': None,
                'completado_por': None, 'completado_en': None}
        lines = [{**self.scope(), 'id': str(uuid4()), 'devolucion_id': identifier,
                  'pedido_linea_id': item['order_item_id'], 'cantidad_solicitada': item['quantity'],
                  'cantidad_autorizada': None, 'cantidad_recibida': None, 'cantidad_reintegrada': None,
                  'condicion': None} for item in normalized]
        result = {'case': case, 'items': lines}
        changes = [book, Mutation('operaciones.pedidos', {'id': order['id']}, order, order),
                   Mutation('operaciones.devoluciones_pedido', {'id': identifier}, None, case),
                   self.history(identifier, 'REQUESTED', reason, stamp),
                   self.context.audit('devolucion', identifier, 'operations.returns.request'),
                   command.mutation(identifier, result)]
        changes.extend(Mutation('operaciones.devolucion_pedido_lineas', {'id': row['id']}, None, row) for row in lines)
        self.context.transact(changes)
        return result

    def decide(self, company, case_id, version, decision, detail):
        self.authorize(company, 'operations.returns.authorize')
        detail = self.detail(detail)
        case = self.required('operaciones.devoluciones_pedido', case_id)
        order = self.required('operaciones.pedidos', case['pedido_id'])
        self.authorize(company, 'operations.returns.authorize', node=order['sucursal_id'])
        self.version(case, version)
        if decision not in ('AUTHORIZED', 'REJECTED') or case['estado'] != 'REQUESTED':
            raise StorageConflict('Requested return and valid decision required')
        book, lines = self.book(order['id']), self.lines(case['id'])
        remaining = self.remaining(order['id'])
        if decision == 'AUTHORIZED' and (order['estado'] != 'DELIVERED' or any(
                row['pedido_linea_id'] not in remaining or row['cantidad_solicitada'] > remaining[row['pedido_linea_id']][1] for row in lines)):
            raise StorageConflict('Authorized returns exceed delivered quantity')
        stamp = datetime.now(timezone.utc).isoformat()
        updated = {**case, 'estado': decision, 'version': case['version'] + 1,
                   'autorizado_por': self.context.actor_id, 'autorizado_en': stamp}
        changes = [book, Mutation('operaciones.devoluciones_pedido', {'id': case['id']}, case, updated),
                   Mutation('operaciones.pedidos', {'id': order['id']}, order, order),
                   self.history(case['id'], decision, detail, stamp),
                   self.context.audit('devolucion', case['id'], 'operations.returns.authorize')]
        after_lines = []
        for row in lines:
            after = {**row, 'cantidad_autorizada': row['cantidad_solicitada']} if decision == 'AUTHORIZED' else row
            changes.append(Mutation('operaciones.devolucion_pedido_lineas', {'id': row['id']}, row, after))
            after_lines.append(after)
        self.context.transact(changes)
        return {'case': updated, 'items': after_lines}

    def receive(self, company, case_id, version, node, items, detail):
        node = str(UUID(str(node)))
        self.authorize(company, 'catalog.inventory.returns.receive', node=node, inventory=True)
        detail = self.detail(detail)
        case = self.required('operaciones.devoluciones_pedido', case_id)
        self.version(case, version)
        if case['estado'] != 'AUTHORIZED':
            raise StorageConflict('Authorized return required')
        node_row = self.required('operaciones.nodos', node)
        lines = self.lines(case['id'])
        if not isinstance(items, list) or len(items) != len(lines) or not lines:
            raise HttpError(400, 'Receipt must account for every return item', code='invalid_request')
        by_id, after_lines, quantities = {row['id']: row for row in lines}, [], []
        order_lines = {row['id']: row for row in self.storage.query('operaciones.pedido_lineas') if row['pedido_id'] == case['pedido_id']}
        seen = set()
        for item in items:
            if not isinstance(item, dict) or not {'return_item_id', 'received_quantity', 'restocked_quantity', 'condition'} <= item.keys():
                raise HttpError(400, 'Invalid receipt item', code='invalid_request')
            identifier = str(UUID(str(item['return_item_id'])))
            if identifier in seen or identifier not in by_id:
                raise StorageConflict('Duplicate or foreign return item')
            seen.add(identifier)
            row = by_id[identifier]
            received, restocked = quantity(item['received_quantity'], zero=True), quantity(item['restocked_quantity'], zero=True)
            condition = item['condition']
            if received > row['cantidad_autorizada'] or restocked > received or condition not in ('SELLABLE', 'DAMAGED', 'INCOMPLETE', 'OTHER') or (condition == 'DAMAGED' and restocked > 0):
                raise StorageConflict('Invalid return receipt quantities or condition')
            if restocked:
                quantities.append((order_lines[row['pedido_linea_id']]['producto_id'], restocked))
            after_lines.append({**row, 'cantidad_recibida': received, 'cantidad_reintegrada': restocked, 'condicion': condition})
        stamp = datetime.now(timezone.utc).isoformat()
        updated = {**case, 'estado': 'RECEIVED', 'nodo_recepcion_id': node, 'recibido_por': self.context.actor_id,
                   'recibido_en': stamp, 'version': case['version'] + 1}
        stock = ReservationPlanner(self.storage).restock(node, quantities)
        changes = [self.book(case['pedido_id']), *stock,
                   Mutation('operaciones.nodos', {'id': node}, node_row, node_row),
                   Mutation('operaciones.devoluciones_pedido', {'id': case['id']}, case, updated),
                   self.history(case['id'], 'RECEIVED', detail, stamp),
                   self.context.audit('devolucion', case['id'], 'catalog.inventory.returns.receive')]
        for after in after_lines:
            changes.append(Mutation('operaciones.devolucion_pedido_lineas', {'id': after['id']}, by_id[after['id']], after))
        for change in stock:
            change.after.update(actualizado_por=self.context.actor_id, actualizado_en=stamp)
            movement = str(uuid4())
            changes.append(Mutation('catalogo.movimientos_inventario', {'id': movement}, None,
                {**self.scope(), 'id': movement, 'nodo_id': node, 'producto_id': change.key['producto_id'],
                 'tipo': 'RETURN', 'cantidad': change.after['existencia'] - change.before['existencia'],
                 'anterior': change.before['existencia'], 'nuevo': change.after['existencia'],
                 'motivo': 'RETURN_RECEIVED', 'referencia': case['id'], 'actor_id': self.context.actor_id,
                 'correlation_id': self.context.correlation_id, 'creado_en': stamp}))
        self.context.transact(changes)
        return {'case': updated, 'items': after_lines}
