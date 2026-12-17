"""Canonical tenant catalog selection for Standard operational adapters."""
from .control_plane import operational_context
from .routing import registry_from_environment
from .store import StorageNotActive


def catalog_context(connection, tenant, actor, correlation):
    try:
        company = connection.execute('SELECT plataforma.catalog_operational_company() AS id').fetchone()['id']
    except Exception as error:
        if getattr(error, 'sqlstate', None) == '55000':
            raise StorageNotActive('Tenant catalog requires an unambiguous binding') from error
        raise
    if company is None:
        if any(isinstance(entry, dict) and entry.get('tenant_id') == tenant
               for entry in registry_from_environment().values()):
            raise StorageNotActive('Registered catalog binding unavailable')
        return None
    selected = operational_context(connection, actor, tenant, str(company), correlation)
    if selected is None:
        raise StorageNotActive('Catalog binding changed')
    return selected[0]
