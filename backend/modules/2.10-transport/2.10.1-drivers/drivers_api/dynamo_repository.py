"""Standard driver profiles; Cognito/Uonify identities are never copied here."""
from copy import deepcopy
from datetime import datetime, timezone
from uuid import UUID, uuid4

from standard_serverless import Mutation, StorageConflict
from standard_serverless.commands import Command
from tenant_security.http import HttpError


FIELDS = {'name': 'nombre', 'phone': 'telefono', 'email': 'email', 'status': 'estado',
          'availability': 'disponibilidad', 'access_status': 'acceso_estado', 'user_id': 'usuario_id',
          'vehicle': 'vehiculo', 'license': 'licencia'}


class DynamoDriversRepository:
    def __init__(self, context, sort_key, identity_exists):
        self.context, self.storage = context, context.storage
        self.sort_key, self.identity_exists = sort_key, identity_exists

    def authorize(self, company, permission, node=None):
        if str(UUID(str(company))) != self.storage.scope.company_id:
            raise PermissionError('Company differs from operational binding')
        self.context.require('erp.transport', permission, node)

    def required(self, identifier):
        row = self.storage.get('transporte.repartidores', {'id': str(UUID(str(identifier)))})
        if row is None:
            raise HttpError(404, 'Driver not found', code='not_found')
        return row

    def project(self, row):
        result = {name: deepcopy(row.get(field)) for name, field in FIELDS.items()}
        result.update(id=row['id'], code=row['codigo'], external_reference=row.get('referencia_externa'),
                      version=row['version'], updated_at=row['actualizado_en'])
        result['node_ids'] = [a['nodo_id'] for a in self.storage.query('transporte.repartidor_nodos')
                              if a['repartidor_id'] == row['id'] and a['activo'] is True]
        return result

    def list(self, company, node, status, limit):
        self.authorize(company, 'transport.drivers.read', node)
        if not 1 <= limit <= 100:
            raise HttpError(400, 'Invalid limit', code='invalid_request')
        assignments = self.storage.query('transporte.repartidor_nodos') if node else []
        rows = [r for r in self.storage.query('transporte.repartidores')
                if (status is None or r['estado'] == status) and (not node or any(
                    a['repartidor_id'] == r['id'] and a['nodo_id'] == node and a['activo'] is True for a in assignments))]
        rows.sort(key=lambda r: (self.sort_key(r['nombre']), r['id']))
        return [self.project(r) for r in rows[:limit]]

    def get(self, company, identifier):
        self.authorize(company, 'transport.drivers.read')
        return self.project(self.required(identifier))

    def validate(self, row):
        if (not isinstance(row['nombre'], str) or not 1 <= len(row['nombre'].strip()) <= 200
                or not isinstance(row['telefono'], str) or not 5 <= len(row['telefono'].strip()) <= 40
                or not isinstance(row['vehiculo'], dict) or not isinstance(row['licencia'], dict)
                or row['estado'] not in ('ACTIVE', 'INACTIVE', 'SUSPENDED')
                or row['disponibilidad'] not in ('OFFLINE', 'AVAILABLE', 'ON_ROUTE')
                or row['acceso_estado'] not in ('PENDING', 'LINKED', 'ERROR', 'DISABLED')):
            raise HttpError(400, 'Invalid driver profile', code='invalid_request')
        if row.get('usuario_id') and self.identity_exists(row['usuario_id']) is not True:
            raise PermissionError('Driver identity is not visible in the canonical tenant')
        for other in self.storage.query('transporte.repartidores'):
            if other['id'] == row['id']:
                continue
            if any(row.get(field) and other.get(field) == row[field]
                   for field in ('email', 'usuario_id', 'referencia_externa', 'codigo')):
                raise StorageConflict('Driver reference already belongs to another profile')

    def commit(self, identifier, action, mutations):
        audit = self.context.audit('repartidor', identifier, action)
        audit.after['module_code'] = '2.10.1-drivers'
        self.context.transact([*mutations, audit])

    def create(self, company, payload, key):
        self.authorize(company, 'transport.drivers.write')
        if (not all(isinstance(payload.get(field), str) for field in ('name', 'phone'))
                or any(payload.get(field) is not None and not isinstance(payload[field], str)
                       for field in ('email', 'external_reference'))):
            raise HttpError(400, 'Invalid driver text fields', code='invalid_request')
        command = Command(self.storage, self.context.actor_id, 'transport.drivers.create', key, payload, key_limit=128)
        replay, result = command.replay()
        if replay:
            return result
        identifier, stamp = str(uuid4()), datetime.now(timezone.utc).isoformat()
        row = {'id': identifier, 'tenant_id': self.storage.scope.tenant_id,
               'codigo': 'DRV-' + identifier.replace('-', '')[:12].upper(), 'nombre': payload['name'].strip(),
               'telefono': payload['phone'].strip(), 'email': (payload.get('email') or '').strip().lower() or None,
               'usuario_id': None, 'estado': 'ACTIVE', 'disponibilidad': 'OFFLINE', 'acceso_estado': 'PENDING',
               'vehiculo': deepcopy(payload.get('vehicle', {})), 'licencia': deepcopy(payload.get('license', {})),
               'referencia_externa': (payload.get('external_reference') or '').strip() or None,
               'creado_por': self.context.actor_id, 'creado_en': stamp, 'actualizado_en': stamp, 'version': 1}
        self.validate(row)
        result = self.project(row)
        self.commit(identifier, 'transport.drivers.create', [
            Mutation('transporte.repartidores', {'id': identifier}, None, row), command.mutation(identifier, result)])
        return result

    def update(self, company, identifier, payload):
        self.authorize(company, 'transport.drivers.write')
        current = self.required(identifier)
        if type(payload.get('version')) is not int or current['version'] != payload['version']:
            raise StorageConflict('Stale driver version')
        if set(payload) - set(FIELDS) - {'version'}:
            raise HttpError(400, 'Unknown driver field', code='invalid_request')
        updated = deepcopy(current)
        for name, field in FIELDS.items():
            if name in payload:
                value = payload[name]
                if name in ('name', 'phone'):
                    if not isinstance(value, str):
                        raise HttpError(400, 'Invalid driver text', code='invalid_request')
                    value = value.strip() or current[field]
                if name == 'email':
                    value = value.strip().lower() or None if isinstance(value, str) else None
                if name == 'user_id':
                    value = str(UUID(value)) if value else None
                updated[field] = deepcopy(value)
        self.validate(updated)
        updated.update(version=current['version'] + 1, actualizado_en=datetime.now(timezone.utc).isoformat())
        self.commit(current['id'], 'transport.drivers.update', [Mutation('transporte.repartidores', {'id': current['id']}, current, updated)])
        return self.project(updated)

    def assign(self, company, node, identifier, active):
        node = str(UUID(str(node)))
        self.authorize(company, 'transport.drivers.assign', node)
        driver = self.required(identifier)
        node_row = self.storage.get('operaciones.nodos', {'id': node})
        if node_row is None or type(active) is not bool:
            raise HttpError(400, 'Valid node and assignment required', code='invalid_request')
        key = {'tenant_id': self.storage.scope.tenant_id, 'empresa_id': self.storage.scope.company_id,
               'nodo_id': node, 'repartidor_id': driver['id']}
        before = self.storage.get('transporte.repartidor_nodos', key)
        after = {**key, 'activo': active, 'asignado_en': datetime.now(timezone.utc).isoformat()}
        self.commit(driver['id'], 'transport.drivers.assign', [
            Mutation('transporte.repartidor_nodos', key, before, after),
            Mutation('operaciones.nodos', {'id': node}, node_row, node_row),
            Mutation('transporte.repartidores', {'id': driver['id']}, driver, driver)])
        return self.project(driver)
