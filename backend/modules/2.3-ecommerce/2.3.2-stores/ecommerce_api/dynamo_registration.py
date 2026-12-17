"""Register a verified control-plane principal as a buyer in the selected store."""
from uuid import uuid4
from standard_serverless.store import Mutation, StorageConflict
from .dynamo_customer import text


def register_customer(portal, actor, name, domain):
    store = portal.projection.store(domain)
    name = text(name, 1, 200)
    tenant = portal.storage.scope.tenant_id
    index = {'user_id': actor}

    def existing():
        links = [row for row in portal.storage.query('ventas_digitales.cliente_identidades')
                 if row['user_id'] == actor]
        if len(links) > 1:
            raise StorageConflict('Ambiguous customer link')
        return links[0]['cliente_id'] if links else None

    linked = existing()
    if linked:
        return {'customer_id': linked, 'created': False}
    customer = str(uuid4())
    profile = str(uuid4())
    scope = portal.scoped_key(customer)
    role = {'tenant_id': tenant, 'tercero_id': customer, 'rol': 'cliente'}
    now = portal.now()
    records = [
        ('runtime.customer_registrations', index, {**index, 'cliente_id': customer}),
        ('catalogo.terceros', {'id': customer}, {'id': customer, 'tenant_id': tenant, 'nombre': name,
            'codigo': 'WEB-' + customer.replace('-', '')[:12].upper(), 'version': 1, 'datos_administrativos': None}),
        ('catalogo.roles_tercero', role, role),
        ('administracion.perfiles_tercero', {'id': profile}, {**role, 'empresa_id': scope['empresa_id'],
            'id': profile, 'creado_por': actor, 'creado_en': now, 'version': 1, 'nodos_version': 0,
            'sucursal_id': None, 'condicion_id': None, 'datos_comerciales': {}}),
        ('ventas_digitales.cliente_identidades', scope, {**scope, 'user_id': actor, 'creado_en': now}),
        ('ventas_digitales.cliente_perfiles', scope, {**scope, 'telefono': None, 'fecha_nacimiento': None,
            'foto_url': None, 'actualizado_en': now})]
    try:
        portal.commit([Mutation(table, key, None, row) for table, key, row in records] + [
            Mutation('ventas_digitales.tiendas', {'id': store['id']}, store, store),
            portal.audit(actor, 'cliente', customer, 'storefront.customer.register')])
    except StorageConflict:
        linked = existing()
        if linked:
            return {'customer_id': linked, 'created': False}
        raise
    return {'customer_id': customer, 'created': True}
