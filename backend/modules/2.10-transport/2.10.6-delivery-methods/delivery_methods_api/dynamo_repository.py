"""Bound Standard delivery configuration and store publication."""
from copy import deepcopy
from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID, uuid4

from standard_serverless import Mutation, StorageConflict
from standard_serverless.buffer import AtomicBuffer
from standard_serverless.commands import Command
from standard_serverless.delivery import calculate
from standard_serverless.shipping import connected
from tenant_security.http import HttpError


class DynamoDeliveryMethodsRepository:
    def __init__(self, context, sort_key, canonical_currency):
        self.context, self.storage = context, AtomicBuffer(context.storage)
        self.sort_key, self.canonical_currency = sort_key, canonical_currency

    def scope(self, **fields):
        return {'tenant_id': self.storage.scope.tenant_id, 'empresa_id': self.storage.scope.company_id, **fields}

    def authorize(self, company, write=False):
        if str(UUID(str(company))) != self.storage.scope.company_id:
            raise PermissionError('Company differs from operational binding')
        self.context.require('erp.transport', 'transport.delivery_methods.write' if write else 'transport.delivery_methods.read')

    def company_currency(self, company):
        self.authorize(company)
        return self.canonical_currency(company)

    def required(self, table, identifier):
        row = self.storage.get(table, {'id': str(UUID(str(identifier)))})
        if row is None:
            raise HttpError(404, 'Record not found', code='not_found')
        return row

    def put(self, table, before, after, key=None):
        self.storage.transact([Mutation(table, key or {'id': (after or before)['id']}, before, after)], uuid4().hex)

    def project(self, row):
        result = {name: deepcopy(row.get(field)) for name, field in {
            'id': 'id', 'type': 'tipo', 'name': 'nombre', 'description': 'descripcion', 'active': 'activo',
            'priority': 'prioridad', 'version': 'version', 'created_at': 'creado_en', 'updated_at': 'actualizado_en',
            'archived_at': 'archivado_en', 'archive_reason': 'motivo_archivo'}.items()}
        nodes = sorted(r['nodo_id'] for r in self.storage.query('transporte.metodo_entrega_nodos') if r['metodo_id'] == row['id'])
        result['configuration'] = {**deepcopy(row['configuracion']), 'node_ids': nodes}
        return result

    def get(self, company, identifier):
        self.authorize(company)
        return self.project(self.required('transporte.metodos_entrega', identifier))

    def list(self, company, active, status, limit):
        self.authorize(company)
        rows = [r for r in self.storage.query('transporte.metodos_entrega')
                if bool(r.get('archivado_en')) == (status == 'ARCHIVED') and (active is None or r['activo'] == active)]
        rows.sort(key=lambda r: (r['prioridad'], self.sort_key(r['nombre']), r['id']))
        return [self.project(r) for r in rows[:limit]]

    def finish(self, identifier, action):
        audit = self.context.audit('metodo_entrega', identifier, action)
        audit.after['module_code'] = '2.10.6-delivery-methods'
        self.storage.transact([audit], uuid4().hex)
        self.storage.commit()
        self.storage.changes.clear()

    def synchronize(self, row, configuration):
        nodes = [str(UUID(str(value))) for value in configuration.get('node_ids', [])]
        if len(set(nodes)) != len(nodes):
            raise HttpError(400, 'Duplicate node', code='invalid_request')
        for old in self.storage.query('transporte.metodo_entrega_nodos'):
            if old['metodo_id'] == row['id']:
                self.put('transporte.metodo_entrega_nodos', old, None,
                         {k: old[k] for k in ('tenant_id', 'empresa_id', 'metodo_id', 'nodo_id')})
        for node in nodes:
            current = self.required('operaciones.nodos', node)
            self.put('operaciones.nodos', current, current)
            key = self.scope(metodo_id=row['id'], nodo_id=node)
            self.put('transporte.metodo_entrega_nodos', self.storage.get('transporte.metodo_entrega_nodos', key), key, key)

    def validate(self, row):
        if (row['tipo'] not in ('PICKUP', 'OWN_DELIVERY', 'EXTERNAL_CARRIER')
                or not isinstance(row['nombre'], str) or not 2 <= len(row['nombre'].strip()) <= 120
                or type(row['activo']) is not bool or type(row['prioridad']) not in (int, Decimal)
                or not Decimal(row['prioridad']).is_finite() or int(row['prioridad']) != row['prioridad']
                or not 0 <= row['prioridad'] <= 10000 or not isinstance(row['configuracion'], dict)):
            raise HttpError(400, 'Invalid delivery method', code='invalid_request')
        if any(r['id'] != row['id'] and r['nombre'] == row['nombre'] for r in self.storage.query('transporte.metodos_entrega')):
            raise StorageConflict('Delivery method name is already used')
        if row['tipo'] == 'EXTERNAL_CARRIER' and row['activo']:
            self.storage.transact(connected(self.storage, row['id']), uuid4().hex)

    def create(self, company, payload, key):
        self.authorize(company, True)
        command = Command(self.storage, self.context.actor_id, 'transport.delivery_methods.create', key, payload, key_limit=128)
        replay, result = command.replay()
        if replay:
            return result
        identifier, stamp = str(uuid4()), datetime.now(timezone.utc).isoformat()
        row = {**self.scope(), 'id': identifier, 'tipo': payload['type'], 'nombre': payload['name'].strip(),
            'descripcion': payload.get('description'), 'activo': False, 'prioridad': 100,
            'configuracion': deepcopy(payload.get('configuration', {})), 'version': 1,
            'creado_por': self.context.actor_id, 'creado_en': stamp, 'actualizado_en': stamp}
        self.validate(row)
        self.put('transporte.metodos_entrega', None, row)
        self.synchronize(row, row['configuracion'])
        result = self.project(row)
        self.storage.transact([command.mutation(identifier, result)], uuid4().hex)
        self.finish(identifier, 'transport.delivery_methods.create')
        return result

    def change(self, company, identifier, payload, *, archived=False):
        self.authorize(company, True)
        row = self.required('transporte.metodos_entrega', identifier)
        if type(payload.get('version')) is not int or payload['version'] != row['version']:
            raise StorageConflict('Stale delivery method version')
        if bool(row.get('archivado_en')) != archived:
            raise StorageConflict('Delivery method archive state differs')
        return row

    def update(self, company, identifier, payload):
        row = self.change(company, identifier, payload)
        updated = deepcopy(row)
        for name, field in {'name': 'nombre', 'description': 'descripcion', 'active': 'activo',
                            'priority': 'prioridad', 'configuration': 'configuracion'}.items():
            if name in payload:
                updated[field] = deepcopy(payload[name])
        self.validate(updated)
        if 'configuration' in payload:
            self.synchronize(row, updated['configuracion'])
        updated.update(version=row['version'] + 1, actualizado_en=datetime.now(timezone.utc).isoformat())
        self.put('transporte.metodos_entrega', row, updated)
        self.finish(identifier, 'transport.delivery_methods.update')
        return self.project(updated)

    def archive(self, company, identifier, payload):
        row = self.change(company, identifier, payload)
        stamp = datetime.now(timezone.utc).isoformat()
        updated = {**row, 'activo': False, 'archivado_en': stamp, 'archivado_por': self.context.actor_id,
                   'motivo_archivo': payload['reason'].strip(), 'actualizado_en': stamp, 'version': row['version'] + 1}
        self.put('transporte.metodos_entrega', row, updated)
        for publication in self.storage.query('ventas_digitales.tienda_metodos_entrega'):
            if publication['metodo_id'] == identifier:
                key = {k: publication[k] for k in ('tenant_id', 'empresa_id', 'tienda_id', 'metodo_id', 'nodo_id')}
                self.put('ventas_digitales.tienda_metodos_entrega', publication,
                    {**publication, 'habilitado': False, 'predeterminado': False,
                     'version': publication['version'] + 1, 'actualizado_en': stamp}, key)
        self.finish(identifier, 'transport.delivery_methods.archive')
        return self.project(updated)

    def restore(self, company, identifier, payload):
        row = self.change(company, identifier, payload, archived=True)
        updated = {**row, 'activo': False, 'archivado_en': None, 'archivado_por': None, 'motivo_archivo': None,
                   'actualizado_en': datetime.now(timezone.utc).isoformat(), 'version': row['version'] + 1}
        self.put('transporte.metodos_entrega', row, updated)
        self.finish(identifier, 'transport.delivery_methods.restore')
        return self.project(updated)

    def bind_provider(self, company, identifier, payload):
        row = self.change(company, identifier, payload)
        if row['tipo'] != 'EXTERNAL_CARRIER':
            raise StorageConflict('Only external carriers bind NEXUS')
        key = self.scope(metodo_id=identifier)
        before = self.storage.get('transporte.metodo_entrega_proveedor', key)
        binding = {**key, 'provider_code': payload['provider_code'], 'connection_ref': payload['connection_ref'],
                   'vinculado_por': self.context.actor_id, 'vinculado_en': datetime.now(timezone.utc).isoformat()}
        self.put('transporte.metodo_entrega_proveedor', before, binding, key)
        self.storage.transact(connected(self.storage, identifier), uuid4().hex)
        updated = {**row, 'activo': False, 'version': row['version'] + 1, 'actualizado_en': binding['vinculado_en']}
        self.put('transporte.metodos_entrega', row, updated)
        self.finish(identifier, 'transport.delivery_methods.provider_bound')
        return {**self.project(updated), 'provider_binding': {**payload, 'status': 'CONNECTED'}}

    def store_methods(self, company, store):
        if str(UUID(str(company))) != self.storage.scope.company_id:
            raise PermissionError('Company differs from binding')
        self.context.require('digital_sales.ecommerce', 'digital_sales.ecommerce.read')
        self.required('ventas_digitales.tiendas', store)
        rows = [r for r in self.storage.query('ventas_digitales.tienda_metodos_entrega') if r['tienda_id'] == store]
        rows.sort(key=lambda r: (r['orden'], r['metodo_id'], r['nodo_id']))
        return [{'method_id': r['metodo_id'], 'node_id': r['nodo_id'], 'enabled': r['habilitado'],
            'position': r['orden'], 'default': r['predeterminado'], 'configuration': deepcopy(r['configuracion']),
            'version': r['version'], 'method': self.project(self.required('transporte.metodos_entrega', r['metodo_id']))} for r in rows]

    def save_store_methods(self, company, store, items):
        self.store_methods(company, store)
        self.context.require('digital_sales.ecommerce', 'digital_sales.ecommerce.write')
        if not isinstance(items, list) or len(items) > 50 or sum(bool(i.get('enabled', True) and i.get('default', False)) for i in items) > 1:
            raise HttpError(400, 'Invalid delivery publication', code='invalid_request')
        seen = set()
        for old in self.storage.query('ventas_digitales.tienda_metodos_entrega'):
            if old['tienda_id'] == store:
                self.put('ventas_digitales.tienda_metodos_entrega', old, None,
                    {k: old[k] for k in ('tenant_id', 'empresa_id', 'tienda_id', 'metodo_id', 'nodo_id')})
        for item in items:
            method = self.required('transporte.metodos_entrega', item['method_id'])
            node = self.required('operaciones.nodos', item['node_id'])
            key = self.scope(tienda_id=store, metodo_id=method['id'], nodo_id=node['id'])
            if (method['id'], node['id']) in seen or method.get('archivado_en'):
                raise StorageConflict('Duplicate or archived delivery publication')
            seen.add((method['id'], node['id']))
            if method['tipo'] == 'EXTERNAL_CARRIER' and item.get('enabled', True):
                self.storage.transact(connected(self.storage, method['id']), uuid4().hex)
            self.put('transporte.metodos_entrega', method, method)
            self.put('operaciones.nodos', node, node)
            self.put('ventas_digitales.tienda_metodos_entrega', None, {**key, 'habilitado': item.get('enabled', True),
                'orden': item.get('position', 100), 'predeterminado': item.get('default', False),
                'configuracion': deepcopy(item.get('configuration', {})), 'version': 1,
                'actualizado_en': datetime.now(timezone.utc).isoformat()}, key)
        self.finish(store, 'digital_sales.store_delivery_methods.update')
        return self.store_methods(company, store)

    @staticmethod
    def preview_quote(rule, subtotal, distance):
        return calculate(rule, subtotal, distance)
