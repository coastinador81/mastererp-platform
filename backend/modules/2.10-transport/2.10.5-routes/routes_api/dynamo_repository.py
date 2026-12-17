"""Company-bound route commands; identities and capabilities stay in Uonify."""
from copy import deepcopy
from datetime import date, datetime, timezone
from uuid import UUID, uuid4

from standard_serverless import Mutation, StorageConflict
from standard_serverless.buffer import AtomicBuffer
from standard_serverless.commands import Command
from tenant_security.http import HttpError
from .dynamo_delivery import DeliveryCommands


class DynamoRoutesRepository(DeliveryCommands):
    def __init__(self, context):
        self.context, self.storage = context, AtomicBuffer(context.storage)

    def scope(self, **fields):
        return {'tenant_id': self.storage.scope.tenant_id, 'empresa_id': self.storage.scope.company_id, **fields}

    def authorize(self, company, write=False, node=None):
        if str(UUID(str(company))) != self.storage.scope.company_id:
            raise PermissionError('Company differs from operational binding')
        self.context.require('erp.operations', 'operations.routes.write' if write else 'operations.routes.read', node)

    def required(self, table, identifier):
        row = self.storage.get(table, {'id': str(UUID(str(identifier)))})
        if row is None:
            raise HttpError(404, 'Record not found', code='not_found')
        return row

    def put(self, table, before, after, key=None):
        key = key or {'id': (after or before)['id']}
        self.storage.transact([Mutation(table, key, before, after)], uuid4().hex)

    def route(self, company, identifier, write=False):
        self.authorize(company, write)
        row = self.required('operaciones.rutas', identifier)
        self.authorize(company, write, row['nodo_id'])
        return row

    def stops(self, identifier):
        return sorted((r for r in self.storage.query('operaciones.ruta_paradas') if r['ruta_id'] == identifier),
                      key=lambda r: r['secuencia'])

    def project(self, row):
        result = {name: row.get(field) for name, field in {
            'id': 'id', 'node_id': 'nodo_id', 'driver_id': 'repartidor_id', 'date': 'fecha',
            'status': 'estado', 'delivery_window_ref': 'ventana_ref', 'version': 'version',
            'created_at': 'creado_en', 'updated_at': 'actualizado_en', 'archived_at': 'archivado_en',
            'archived_by': 'archivado_por', 'archive_reason': 'archivo_motivo'}.items()}
        result['stops'] = []
        for stop in self.stops(row['id']):
            order = self.required('operaciones.pedidos', stop['pedido_id'])
            profile_key = self.scope(cliente_id=order['cliente_id'])
            profile = self.storage.get('ventas_digitales.cliente_perfiles', profile_key) or {}
            customer = order.get('cliente_snapshot') or {}
            lines = sorted((line for line in self.storage.query('operaciones.pedido_lineas')
                            if line['pedido_id'] == order['id']), key=lambda line: line['posicion'])
            result['stops'].append({'order_id': order['id'], 'order_number': order['numero'],
                'sequence': stop['secuencia'], 'status': stop['estado'], 'evidence': deepcopy(stop['evidencia']),
                'updated_at': stop['actualizado_en'], 'delivery': deepcopy(order.get('entrega_snapshot')),
                'customer': {'name': customer.get('name'), 'phone': customer.get('phone') or profile.get('telefono')},
                'items': [{'id': line['id'], 'product_id': line['producto_id'], 'name': line['producto_nombre'],
                           'quantity': line['cantidad'], 'position': line['posicion']} for line in lines]})
        return result

    def get(self, company, identifier):
        return self.project(self.route(company, identifier))

    def list(self, company, status, query, limit, offset):
        self.authorize(company)
        if not 1 <= limit <= 100 or offset < 0 or query is not None and len(query) > 120:
            raise HttpError(400, 'Invalid directory parameters', code='invalid_request')
        rows = [row for row in self.storage.query('operaciones.rutas')
                if not row.get('archivado_en') and (status is None or row['estado'] == status)]
        needle = (query or '').strip().lower()
        if needle:
            def matches(row):
                orders = [self.required('operaciones.pedidos', stop['pedido_id']) for stop in self.stops(row['id'])]
                return (needle in row['id'].lower() or any(needle in order['numero'].lower()
                        or needle in (order.get('cliente_snapshot', {}).get('name') or '').lower() for order in orders))
            rows = [row for row in rows if matches(row)]
        # UUID tie-break ascending, date/time descending, as the SQL directory.
        rows.sort(key=lambda row: row['id'])
        rows.sort(key=lambda row: (str(row['fecha']), str(row['creado_en'])), reverse=True)
        selected = rows[offset:offset + limit]
        return {'items': [self.project(row) for row in selected], 'total': len(rows),
                'next_offset': offset + len(selected) if offset + len(selected) < len(rows) else None}

    def event(self, order, status, reason, detail, stamp):
        identifier = str(uuid4())
        self.put('operaciones.pedido_eventos', None, {**self.scope(), 'id': identifier,
            'pedido_id': order['id'], 'estado_anterior': order['estado'], 'estado_nuevo': status,
            'motivo': reason, 'detalle': detail, 'actor_id': self.context.actor_id,
            'correlation_id': self.context.correlation_id, 'creado_en': stamp})

    def finish(self, identifier, action):
        audit = self.context.audit('ruta', identifier, action)
        audit.after['module_code'] = '2.10.5-routes'
        self.storage.transact([audit], uuid4().hex)
        self.storage.commit()
        self.storage.changes.clear()

    def create(self, company, payload, key):
        node = str(UUID(str(payload['node_id'])))
        self.authorize(company, True, node)
        identifiers = payload['order_ids']
        if not isinstance(identifiers, list) or not identifiers:
            raise HttpError(400, 'Orders required', code='invalid_request')
        identifiers = [str(UUID(str(value))) for value in identifiers]
        if len(set(identifiers)) != len(identifiers):
            raise HttpError(400, 'Duplicate order', code='invalid_request')
        when = date.fromisoformat(payload['date']).isoformat()
        command = Command(self.storage, self.context.actor_id, 'operations.routes.create', key, payload, key_limit=128)
        replay, result = command.replay()
        if replay:
            return result
        node_row = self.required('operaciones.nodos', node)
        self.put('operaciones.nodos', node_row, node_row)
        identifier, stamp = str(uuid4()), datetime.now(timezone.utc).isoformat()
        row = {**self.scope(), 'id': identifier, 'nodo_id': node, 'repartidor_id': None, 'fecha': when,
               'estado': 'PLANNED', 'ventana_ref': payload.get('delivery_window_ref'), 'version': 1,
               'creado_por': self.context.actor_id, 'creado_en': stamp, 'actualizado_en': stamp}
        self.put('operaciones.rutas', None, row)
        for sequence, order_id in enumerate(identifiers, 1):
            order = self.required('operaciones.pedidos', order_id)
            if order['estado'] != 'READY' or order.get('ruta_ref'):
                raise StorageConflict('Order is not route-ready')
            if (order.get('metodo_entrega_snapshot') or {}).get('type') in ('PICKUP', 'EXTERNAL_CARRIER'):
                raise StorageConflict('Delivery method cannot use an internal route')
            if self.failed_return_pending(order):
                raise StorageConflict('Physical failed-delivery return is pending')
            self.put('operaciones.pedidos', order, {**order, 'ruta_ref': identifier,
                     'version': order['version'] + 1, 'actualizado_en': stamp})
            stop_key = self.scope(ruta_id=identifier, pedido_id=order_id)
            self.put('operaciones.ruta_paradas', None, {**stop_key, 'secuencia': sequence,
                'estado': 'PENDING', 'evidencia': {}, 'actualizado_en': stamp}, stop_key)
        result = self.project(row)
        self.storage.transact([command.mutation(identifier, result)], uuid4().hex)
        self.finish(identifier, 'operations.routes.create')
        return result

    def assign(self, company, identifier, payload):
        row = self.route(company, identifier, True)
        self.version(row, payload)
        driver = self.required('transporte.repartidores', payload['driver_id'])
        assignments = self.storage.query('transporte.repartidor_nodos')
        if (row['estado'] != 'PLANNED' or row.get('archivado_en') or driver['estado'] != 'ACTIVE'
                or driver['disponibilidad'] != 'AVAILABLE' or not any(a['repartidor_id'] == driver['id']
                and a['nodo_id'] == row['nodo_id'] and a['activo'] is True for a in assignments)):
            raise StorageConflict('Driver is unavailable at this node')
        # Guard the observed driver even though assignment itself does not change availability.
        self.put('transporte.repartidores', driver, driver)
        row = self.change_route(row, estado='ASSIGNED', repartidor_id=driver['id'])
        self.finish(identifier, 'operations.routes.assign')
        return self.project(row)

    @staticmethod
    def version(row, payload):
        if type(payload.get('version')) is not int or payload['version'] != row['version']:
            raise StorageConflict('Stale route version')

    def change_route(self, row, **changes):
        updated = {**row, **changes, 'version': row['version'] + 1,
                   'actualizado_en': datetime.now(timezone.utc).isoformat()}
        self.put('operaciones.rutas', row, updated)
        return updated

    def driver_available(self, row):
        if row.get('repartidor_id') and not any(other['id'] != row['id']
                and other.get('repartidor_id') == row['repartidor_id']
                and other['estado'] in ('ASSIGNED', 'IN_ROUTE') and not other.get('archivado_en')
                for other in self.storage.query('operaciones.rutas')):
            driver = self.required('transporte.repartidores', row['repartidor_id'])
            self.put('transporte.repartidores', driver, {**driver, 'disponibilidad': 'AVAILABLE',
                'version': driver['version'] + 1, 'actualizado_en': datetime.now(timezone.utc).isoformat()})

    def transition(self, company, identifier, payload):
        row = self.route(company, identifier, True)
        self.version(row, payload)
        status = payload.get('status')
        if row.get('archivado_en') or (row['estado'], status) not in (
                ('ASSIGNED', 'IN_ROUTE'), ('IN_ROUTE', 'COMPLETED'),
                ('PLANNED', 'CANCELLED'), ('ASSIGNED', 'CANCELLED')):
            raise StorageConflict('Invalid route transition')
        if status == 'COMPLETED' and any(s['estado'] == 'PENDING' for s in self.stops(identifier)):
            raise StorageConflict('Stops are still pending')
        if status == 'IN_ROUTE':
            self.start_orders(row)
        row = self.change_route(row, estado=status)
        if status in ('COMPLETED', 'CANCELLED'):
            self.driver_available(row)
        self.finish(identifier, 'operations.routes.transition')
        return self.project(row)

    def start_orders(self, row):
        driver = self.required('transporte.repartidores', row['repartidor_id'])
        if driver['estado'] != 'ACTIVE':
            raise StorageConflict('Driver inactive')
        stamp = datetime.now(timezone.utc).isoformat()
        for stop in self.stops(row['id']):
            order = self.required('operaciones.pedidos', stop['pedido_id'])
            if stop['estado'] != 'PENDING' or order['estado'] != 'READY' or order.get('ruta_ref') != row['id']:
                raise StorageConflict('Order is no longer ready on this route')
            self.put('operaciones.pedidos', order, {**order, 'estado': 'OUT_FOR_DELIVERY',
                'version': order['version'] + 1, 'actualizado_en': stamp})
            self.event(order, 'OUT_FOR_DELIVERY', 'DRIVER_ROUTE_STARTED', None, stamp)
        self.put('transporte.repartidores', driver, {**driver, 'disponibilidad': 'ON_ROUTE',
            'version': driver['version'] + 1, 'actualizado_en': stamp})

    def archive(self, company, identifier, payload):
        row = self.route(company, identifier, True)
        self.version(row, payload)
        reason = payload.get('reason')
        if not isinstance(reason, str) or not 3 <= len(reason.strip()) <= 300:
            raise HttpError(400, 'Archive reason required', code='invalid_request')
        if row.get('archivado_en'):
            return self.project(row)
        stamp = datetime.now(timezone.utc).isoformat()
        for stop in self.stops(identifier):
            order = self.required('operaciones.pedidos', stop['pedido_id'])
            if stop['estado'] != 'PENDING' or order.get('ruta_ref') != identifier or order['estado'] not in ('READY', 'OUT_FOR_DELIVERY'):
                continue
            updated = {**order, 'estado': 'READY', 'ruta_ref': None, 'version': order['version'] + 1, 'actualizado_en': stamp}
            self.put('operaciones.pedidos', order, updated)
            if order['estado'] == 'OUT_FOR_DELIVERY':
                self.event(order, 'READY', 'ROUTE_ARCHIVED', reason.strip(), stamp)
        row = self.change_route(row, estado='CANCELLED' if row['estado'] in ('PLANNED', 'ASSIGNED', 'IN_ROUTE') else row['estado'],
            archivado_en=stamp, archivado_por=self.context.actor_id, archivo_motivo=reason.strip())
        self.driver_available(row)
        self.finish(identifier, 'operations.routes.archive')
        return self.project(row)
