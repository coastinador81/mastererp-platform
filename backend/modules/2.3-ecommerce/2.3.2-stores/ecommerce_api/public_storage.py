"""Choose public read storage using the domain registered by the control plane."""
import os
from uuid import UUID

from standard_serverless.collation import configured_sort_key
from standard_serverless.routing import open_store, registry_from_environment, target_from_rows
from standard_serverless.store import StorageNotActive
from tenant_security.http import HttpError
from .dynamo_public import PublicEcommerceProjection


def public_repository(connection, tenant, domain):
    if not isinstance(domain, str) or not domain or len(domain) > 253:
        raise HttpError(400, 'Valid store domain required', code='invalid_request')
    tenant = str(UUID(tenant))
    registry = registry_from_environment()
    rows = connection.execute(
        'SELECT binding FROM plataforma.storefront_public_binding(%s) binding', (domain,)
    ).fetchall()
    if len(rows) > 1:
        raise StorageNotActive('Ambiguous public storefront binding')
    if not rows:
        # A missing domain after activation must never reopen the SQL checkout catalog.
        if any(isinstance(entry, dict) and entry.get('tenant_id') == tenant for entry in registry.values()):
            raise HttpError(404, 'Store domain unavailable', code='not_found')
        return None
    binding = rows[0]['binding']
    target = target_from_rows(tenant, binding['company_id'], [binding], registry,
                              account=os.environ.get('STANDARD_AWS_ACCOUNT_ID'),
                              environment=os.environ.get('STANDARD_ENVIRONMENT', 'DEV'),
                              region=os.environ.get('AWS_REGION'))
    if target is None:
        return None
    import boto3
    storage = open_store(boto3.client('dynamodb', region_name=target.region), target)
    return PublicEcommerceProjection(storage, configured_sort_key())
