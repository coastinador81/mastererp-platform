"""Standard order read model and notes, preserving the administrative API shape.

Identity display names and Finance subscription remain canonical control-plane
lookups. Neither is inferred from a browser payload or copied into this store.
"""
from copy import deepcopy
from datetime import date, datetime, timezone
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from standard_serverless import Mutation, StorageConflict
from standard_serverless.commands import Command
from standard_serverless.timestamps import parse_instant
from tenant_security.http import HttpError


STATES = frozenset(('PENDING', 'CONFIRMED', 'PREPARING', 'READY', 'OUT_FOR_DELIVERY', 'DELIVERED', 'CANCELLED'))


def instant(value):
    try:
        return parse_instant(value)
    except (ValueError, TypeError, AttributeError):
        raise HttpError(400, 'Invalid timestamp', code='invalid_request') from None


class DynamoOrderReadRepository:
    def __init__(self, context, identity_names, finance_subscription):
        if not callable(identity_names) or not callable(finance_subscription):
            raise ValueError('Canonical identity and subscription resolvers required')
        self.context, self.storage = context, context.storage
        self.identity_names, self.finance_subscription = identity_names, finance_subscription

    def authorize(self, company, *, write=False):
        if str(UUID(str(company))) != self.storage.scope.company_id:
            raise PermissionError('Company differs from binding')
        self.context.require('erp.operations', 'operations.orders.write' if write else 'operations.orders.read')

    def order(self, company, identifier, *, write=False):
        self.authorize(company, write=write)
        row = self.storage.get('operaciones.pedidos', {'id': str(UUID(str(identifier)))})
        if row is None:
            raise HttpError(404, 'Order not found', code='not_found')
        self.context.require('erp.operations', 'operations.orders.write' if write else 'operations.orders.read', row['sucursal_id'])
        return row

    def names(self, identifiers):
        identifiers = sorted(set(identifiers))
        if not identifiers:
            return {}
        values = self.identity_names(self.storage.scope.tenant_id, identifiers)
        if (not isinstance(values, dict) or any(identifier not in values for identifier in identifiers)
                or any(values[identifier] is not None and not isinstance(values[identifier], str) for identifier in identifiers)):
            raise HttpError(503, 'Identity labels could not be resolved', code='identity_unavailable')
        return values

    def projection(self, row, lines):
        mapping = {'company_id': 'empresa_id', 'branch_id': 'sucursal_id', 'customer_id': 'cliente_id',
                   'number': 'numero', 'status': 'estado', 'currency': 'moneda', 'subtotal': 'subtotal',
                   'delivery_fee': 'tarifa_entrega', 'total': 'total', 'customer_snapshot': 'cliente_snapshot',
                   'delivery_snapshot': 'entrega_snapshot', 'payment_snapshot': 'pago_snapshot',
                   'delivery_window_ref': 'ventana_entrega_ref', 'delivery_method': 'metodo_entrega',
                   'route_ref': 'ruta_ref', 'external_reference': 'referencia_externa',
                   'created_at': 'creado_en', 'updated_at': 'actualizado_en'}
        result = {'id': row['id'], 'version': int(row['version']),
                  **{target: deepcopy(row.get(source)) for target, source in mapping.items()}}
        selected = sorted((line for line in lines if line['pedido_id'] == row['id']), key=lambda line: line['posicion'])
        result['items'] = [{'id': line['id'], 'position': int(line['posicion']), 'product_id': line['producto_id'],
                            'product_name': line['producto_nombre'], 'quantity': line['cantidad'],
                            'unit_price': line['precio_unitario'], 'subtotal': line['subtotal']} for line in selected]
        return result

    def review_context(self, row):
        finance = self.finance_subscription(self.storage.scope.tenant_id, self.storage.scope.company_id)
        if type(finance) is not bool:
            raise HttpError(503, 'Finance subscription could not be verified', code='subscription_unavailable')
        def allowed(module, permission):
            return self.context.permission_check(self.context.actor_id, self.storage.scope.tenant_id,
                self.storage.scope.company_id, module, permission, row['sucursal_id']) is True
        return {'finance_required': finance, 'can_review_in_ecommerce': not finance
                and allowed('digital_sales.ecommerce', 'digital_sales.ecommerce.payments.review')
                and allowed('erp.operations', 'operations.orders.write')}

    def notes(self, company, identifier):
        order = self.order(company, identifier)
        notes = [row for row in self.storage.query('operaciones.pedido_notas') if row['pedido_id'] == order['id']]
        names = self.names(row['creado_por'] for row in notes)
        notes.sort(key=lambda row: (instant(row['creado_en']), row['id']))
        return [{'id': row['id'], 'note': row['nota'], 'actor_id': row['creado_por'],
                 'actor_name': names[row['creado_por']], 'created_at': row['creado_en']} for row in notes]

    def get(self, company, identifier):
        row = self.order(company, identifier)
        result = self.projection(row, self.storage.query('operaciones.pedido_lineas'))
        events = [item for item in self.storage.query('operaciones.pedido_eventos') if item['pedido_id'] == row['id']]
        events.sort(key=lambda item: (instant(item['creado_en']), item['id']))
        names = self.names(item['actor_id'] for item in events)
        result['history'] = [{'id': item['id'], 'previous_status': item.get('estado_anterior'),
            'status': item['estado_nuevo'], 'reason': item['motivo'], 'detail': item.get('detalle'),
            'actor_id': item['actor_id'], 'actor_name': names[item['actor_id']], 'created_at': item['creado_en']} for item in events]
        result.update(delivery_method_snapshot=deepcopy(row.get('metodo_entrega_snapshot')),
                      notes=self.notes(company, identifier), payment_review=self.review_context(row),
                      delivery_attempts=self.delivery_attempts(row['id']))
        if row['estado'] in ('READY', 'CANCELLED') and any(item['motivo'] in ('DELIVERY_FAILED', 'FAILED_DELIVERY_RETURN_RECEIVED') for item in events):
            result['failed_delivery_return'] = self.failed_delivery_receipts(row)
        return result

    def delivery_attempts(self, identifier):
        routes = {row['id']: row for row in self.storage.query('operaciones.rutas')}
        drivers = {row['id']: row for row in self.storage.query('transporte.repartidores')}
        attempts = []
        for stop in self.storage.query('operaciones.ruta_paradas'):
            if stop['pedido_id'] != identifier or stop['estado'] not in ('DELIVERED', 'FAILED'):
                continue
            route = routes.get(stop['ruta_id'])
            if route is None:
                continue
            driver = drivers.get(route.get('repartidor_id'))
            attempts.append({'route_id': route['id'], 'route_date': route['fecha'],
                'stop_sequence': int(stop['secuencia']), 'status': stop['estado'],
                'driver_id': driver['id'] if driver else None, 'driver_name': driver['nombre'] if driver else None,
                'evidence': deepcopy(stop['evidencia']), 'updated_at': stop['actualizado_en']})
        attempts.sort(key=lambda row: (instant(row['updated_at']), row['route_id']))
        return attempts

    def failed_delivery_receipts(self, order):
        reservations = [row for row in self.storage.query('catalogo.reservas_inventario')
            if row['id'] == order['reserva_inventario_ref'] or row.get('referencia_externa') == order['reserva_inventario_ref']]
        if len(reservations) != 1:
            raise StorageConflict('Order reservation not found')
        from collections import defaultdict
        from decimal import Decimal
        totals = defaultdict(lambda: {'sellable': Decimal(0), 'damaged': Decimal(0), 'lost': Decimal(0)})
        for receipt in self.storage.query('operaciones.recepciones_entrega_fallida'):
            if receipt['pedido_id'] == order['id']:
                for item in receipt['partidas']:
                    for kind in ('sellable', 'damaged', 'lost'):
                        totals[item['product_id']][kind] += item[kind]
        lines = sorted((line for line in self.storage.query('catalogo.reserva_inventario_lineas')
                        if line['reserva_id'] == reservations[0]['id']), key=lambda line: line['producto_id'])
        return [{'product_id': line['producto_id'], 'quantity': line['cantidad'], **totals[line['producto_id']],
                 'pending': line['cantidad'] - sum(totals[line['producto_id']].values())} for line in lines]

    def list(self, company, filters, limit):
        self.authorize(company)
        if type(limit) is not int or not 1 <= limit <= 100 or filters.get('status') is not None and filters['status'] not in STATES:
            raise HttpError(400, 'Invalid listing parameters', code='invalid_request')
        if type(filters.get('ascending', False)) is not bool:
            raise HttpError(400, 'Invalid sort direction', code='invalid_request')
        after, after_id = filters.get('after'), filters.get('after_id')
        if (after is None) != (after_id is None):
            raise HttpError(400, 'Cursor timestamp and ID required together', code='invalid_request')
        cursor = (instant(after), str(UUID(str(after_id)))) if after is not None else None
        try:
            start, end = [date.fromisoformat(filters[key]) if filters.get(key) is not None else None for key in ('date_from', 'date_to')]
        except (ValueError, TypeError):
            raise HttpError(400, 'Invalid date filter', code='invalid_request') from None
        if start and end and start > end:
            raise HttpError(400, 'Invalid date range', code='invalid_request')
        company_row = self.storage.get('organizacion.companies', {'id': company})
        if company_row is None:
            raise StorageConflict('Bound company not found')
        zone = ZoneInfo(company_row['timezone'])
        query = (filters.get('query') or '').strip().lower()
        payment, node = filters.get('payment'), filters.get('node_id')
        if node is not None:
            node = str(UUID(str(node)))
            self.context.require('erp.operations', 'operations.orders.read', node)
        ascending = filters.get('ascending', False)
        rows = []
        for row in self.storage.query('operaciones.pedidos'):
            created = instant(row['creado_en'])
            local_day = created.astimezone(zone).date()
            snapshot = row['cliente_snapshot']
            haystack = ' '.join(str(value) for value in [row['numero'], snapshot.get('name'), snapshot.get('email'), snapshot.get('phone')] if value is not None).lower()
            if filters.get('status') is not None and row['estado'] != filters['status']:
                continue
            if node is not None and row['sucursal_id'] != node or payment and payment.strip() and row['pago_snapshot'].get('method') != payment:
                continue
            if start and local_day < start or end and local_day > end or query and query not in haystack:
                continue
            key = created, row['id']
            if cursor is not None and (key <= cursor if ascending else key >= cursor):
                continue
            # Apply canonical node authorization before pagination: never leak other nodes.
            allowed = self.context.permission_check(self.context.actor_id, self.storage.scope.tenant_id,
                self.storage.scope.company_id, 'erp.operations', 'operations.orders.read', row['sucursal_id'])
            if allowed is True:
                rows.append(row)
        rows.sort(key=lambda row: (instant(row['creado_en']), row['id']), reverse=not ascending)
        page = rows[:limit]
        branches = {row['id']: row for row in self.storage.query('organizacion.branches')}
        lines = self.storage.query('operaciones.pedido_lineas')
        if any(row['sucursal_id'] not in branches for row in page):
            raise StorageConflict('Order branch not found')
        return {'items': [{**self.projection(row, lines), 'node_name': branches[row['sucursal_id']]['name']} for row in page],
                'next_cursor': {'after': page[-1]['creado_en'], 'after_id': page[-1]['id']} if len(rows) > limit else None}

    def add_note(self, company, identifier, note, idempotency_key):
        order = self.order(company, identifier, write=True)
        if not isinstance(note, str) or not 1 <= len(note.strip()) <= 2000:
            raise HttpError(400, 'Note must contain 1 to 2000 characters', code='invalid_request')
        note = note.strip()
        command = Command(self.storage, self.context.actor_id, 'operations.orders.notes.create', idempotency_key,
                          {'company': company, 'order': order['id'], 'note': note}, key_limit=128)
        replay, result = command.replay()
        if replay:
            return result
        identifier, stamp = str(uuid4()), datetime.now(timezone.utc).isoformat()
        names = self.names([self.context.actor_id])
        result = {'id': identifier, 'note': note, 'actor_id': self.context.actor_id,
                  'actor_name': names[self.context.actor_id], 'created_at': stamp}
        row = {'id': identifier, 'tenant_id': self.storage.scope.tenant_id, 'empresa_id': company,
               'pedido_id': order['id'], 'nota': note, 'creado_por': self.context.actor_id,
               'creado_en': stamp, 'idempotency_key': idempotency_key}
        self.context.transact([Mutation('operaciones.pedidos', {'id': order['id']}, order, order),
            Mutation('operaciones.pedido_notas', {'id': identifier}, None, row),
            command.mutation(identifier, result), self.context.audit('pedido_nota', identifier, 'operations.orders.notes.create')])
        return deepcopy(result)
