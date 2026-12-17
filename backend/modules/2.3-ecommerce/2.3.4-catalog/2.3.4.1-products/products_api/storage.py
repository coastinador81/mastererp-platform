"""Resolve the tenant-owned catalog against its canonical operational binding."""
from standard_serverless.collation import configured_sort_key
from standard_serverless.control_plane import operational_context
from standard_serverless.routing import registry_from_environment
from standard_serverless.store import StorageNotActive
from .dynamo_repository import DynamoProductsRepository
from .repository import ProductsRepository


def products_repository(connection, tenant, actor, correlation):
    try:
        company = connection.execute('SELECT plataforma.catalog_operational_company() AS id').fetchone()['id']
    except Exception as error:
        if getattr(error, 'sqlstate', None) == '55000':
            raise StorageNotActive('Catalog binding is ambiguous') from error
        raise
    if company is None:
        if any(isinstance(entry, dict) and entry.get('tenant_id') == tenant
               for entry in registry_from_environment().values()):
            raise StorageNotActive('Catalog binding unavailable')
        return ProductsRepository(connection), False
    selected = operational_context(connection, actor, tenant, str(company), correlation)
    if selected is None:
        raise StorageNotActive('Catalog binding changed')
    return DynamoProductsRepository(selected[0], configured_sort_key()), True
