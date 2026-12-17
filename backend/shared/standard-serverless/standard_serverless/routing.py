"""Resolve operational storage from canonical control-plane bindings.

The deployment registry contains infrastructure references, never request data.
Only companies without a Standard binding may continue to the legacy repository.
An incomplete, frozen or misconfigured Standard binding never falls back to SQL.
"""
from dataclasses import dataclass
import json
import os
import re
from uuid import UUID

from .store import BoundStore, Scope, StorageNotActive


BINDINGS = '''SELECT b.tenant_id,b.company_id,b.resource_set_id,b.version AS binding_version,
 b.status AS binding_status,r.resource_ref,r.profile,r.status AS resource_status,
 r.contract_version,i.status AS installation_status,i.environment,i.region
 FROM plataforma.company_resource_bindings b
 JOIN plataforma.resource_sets r ON (r.tenant_id,r.installation_id,r.id)=
 (b.tenant_id,b.installation_id,b.resource_set_id)
 JOIN plataforma.customer_installations i ON (i.tenant_id,i.id)=(b.tenant_id,b.installation_id)
 WHERE b.tenant_id=%s::uuid AND b.company_id=%s::uuid
 AND b.status IN ('PLANNED','ACTIVE','MIGRATING')'''


@dataclass(frozen=True)
class Target:
    table: str
    region: str
    scope: Scope
    resource_set_id: str


def registry_from_environment():
    try:
        registry = json.loads(os.environ.get('STANDARD_OPERATIONAL_TARGETS', '{}'))
    except (TypeError, ValueError):
        raise StorageNotActive('Invalid deployment storage registry') from None
    if not isinstance(registry, dict):
        raise StorageNotActive('Invalid deployment storage registry')
    return registry


def resolve_target(connection, tenant, company, registry, *, account, environment, region):
    """Call only after resolving the canonical actor in the SQL transaction.

    Membership/RLS governs binding visibility. The registry also fences a selected
    company whose binding disappears, so it cannot silently resume legacy writes.
    """
    tenant, company = str(UUID(str(tenant))), str(UUID(str(company)))
    if not isinstance(registry, dict):
        raise StorageNotActive('Invalid deployment storage registry')
    rows = connection.execute(BINDINGS, (tenant, company)).fetchall()
    return target_from_rows(tenant, company, rows, registry, account=account, environment=environment, region=region)


def target_from_rows(tenant, company, rows, registry, *, account, environment, region):
    selected = registry.get(company)
    if len(rows) > 1:
        raise StorageNotActive('Ambiguous operational binding')
    binding = rows[0] if rows else None
    if binding is None or binding['profile'] != 'STANDARD_SERVERLESS':
        if selected is not None:
            raise StorageNotActive('Selected company no longer has its Standard binding')
        return None
    if not isinstance(selected, dict):
        raise StorageNotActive('Standard target is not registered by this deployment')
    if (str(binding['tenant_id']) != tenant or str(binding['company_id']) != company
            or binding['binding_status'] != 'ACTIVE' or binding['resource_status'] != 'ACTIVE'
            or binding['installation_status'] != 'ACTIVE' or binding['contract_version'] != 1
            or binding['environment'] != environment or binding['region'] != region):
        raise StorageNotActive('Standard control-plane binding is not active')
    if (not re.fullmatch(r'[0-9]{12}', account or '') or environment not in ('DEV', 'STAGING', 'PRODUCTION')
            or not re.fullmatch(r'[a-z]{2}(-gov)?-[a-z]+-[0-9]+', region or '')):
        raise StorageNotActive('Deployment identity is unavailable')
    version = selected.get('binding_version')
    if (selected.get('tenant_id') != tenant or selected.get('resource_set_id') != str(binding['resource_set_id'])
            or selected.get('resource_ref') != binding['resource_ref']
            or type(version) is not int or version != binding['binding_version']):
        raise StorageNotActive('Deployment registry differs from canonical binding')
    arn = selected.get('table_arn')
    prefix = f'arn:aws:dynamodb:{region}:{account}:table/'
    if not isinstance(arn, str) or not arn.startswith(prefix) or not re.fullmatch(r'[A-Za-z0-9_.-]{3,255}', arn[len(prefix):]):
        raise StorageNotActive('Operational table is outside the deployment account/region')
    resource = str(binding['resource_set_id'])
    return Target(arn[len(prefix):], region, Scope(tenant, company, version, resource), resource)


def open_store(client, target):
    storage = BoundStore(client, target.table, target.scope)
    marker = client.get_item(TableName=target.table, ConsistentRead=True,
        Key={'PK': {'S': target.scope.partition}, 'SK': {'S': 'RUNTIME#STATE'}}).get('Item', {})
    if (marker.get('status', {}).get('S') != 'ACTIVE'
            or marker.get('binding_version', {}).get('N') != str(target.scope.binding_version)
            or marker.get('resource_set_id', {}).get('S') != target.resource_set_id):
        raise StorageNotActive('Operational runtime is not active at this binding')
    return storage
