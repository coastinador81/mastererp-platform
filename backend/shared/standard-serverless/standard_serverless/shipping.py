"""Opaque NEXUS shipping ownership checks shared by publication and checkout."""
from .store import Mutation, StorageConflict


def connected(storage, method_id):
    scope = {'tenant_id': storage.scope.tenant_id, 'empresa_id': storage.scope.company_id}
    key = {**scope, 'metodo_id': method_id}
    binding = storage.get('transporte.metodo_entrega_proveedor', key)
    if binding is None:
        raise StorageConflict('External carrier requires a NEXUS binding')
    connection_key = {**scope, 'capability': 'SHIPPING', 'provider_code': binding['provider_code']}
    connection = storage.get('integraciones.proveedor_conexiones', connection_key)
    if (connection is None or connection['status'] != 'CONNECTED'
            or connection['connection_ref'] != binding['connection_ref']):
        raise StorageConflict('External carrier is not connected in NEXUS')
    return [Mutation('transporte.metodo_entrega_proveedor', key, binding, binding),
            Mutation('integraciones.proveedor_conexiones', connection_key, connection, connection)]
