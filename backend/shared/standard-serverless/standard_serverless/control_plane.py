"""Read-only Uonify identity, capability and subscription bridge.

Requires an authenticated request transaction with its canonical actor/tenant
already set. It never reads or writes operational orders, stock or payments.
"""
from uuid import UUID
import os
from tenant_security.http import HttpError


class ControlPlane:
    def __init__(self, connection, actor, tenant, company):
        self.connection = connection
        self.actor, self.tenant, self.company = [str(UUID(str(value))) for value in (actor, tenant, company)]

    def permission(self, actor, tenant, company, capability, permission, node):
        if (str(actor), str(tenant), str(company)) != (self.actor, self.tenant, self.company):
            return False
        value = self.connection.execute(
            'SELECT plataforma.has_current_tenant_capability(%s,%s,%s::uuid,%s::uuid) AS allowed',
            (capability, permission, company, node)).fetchone()
        return value is not None and value.get('allowed') is True

    def finance(self, tenant, company):
        if (str(tenant), str(company)) != (self.tenant, self.company):
            raise PermissionError('Subscription scope differs')
        row = self.connection.execute(
            "SELECT (plataforma.current_frontend_context()->'modules') ? 'erp.finance' AS enabled").fetchone()
        if row is None or type(row.get('enabled')) is not bool:
            raise HttpError(503, 'Subscription context unavailable', code='subscription_unavailable')
        return row['enabled']

    def names(self, tenant, identifiers):
        if str(tenant) != self.tenant:
            raise PermissionError('Identity scope differs')
        identifiers = [str(UUID(str(value))) for value in identifiers]
        if not identifiers:
            return {}
        # db_connection registers Python lists as JSONB. Bind a UUID-only array
        # literal as text so PostgreSQL can cast it without the JSONB dumper.
        uuid_array = '{' + ','.join(identifiers) + '}'
        # Respect identity RLS. A user hidden by the control plane has no visible
        # name; never take an identity label from an operational snapshot.
        rows = self.connection.execute(
            'SELECT id,display_name FROM plataforma.users WHERE id=ANY(%s::uuid[])', (uuid_array,)).fetchall()
        visible = {str(row['id']): row['display_name'] for row in rows}
        return {identifier: visible.get(identifier) for identifier in identifiers}


def operational_context(connection, actor, tenant, company, correlation):
    """Return (AdminContext, ControlPlane), or None for a legacy company."""
    from .routing import registry_from_environment, resolve_target, open_store
    from .admin import AdminContext
    target = resolve_target(connection, tenant, company, registry_from_environment(),
        account=os.environ.get('STANDARD_AWS_ACCOUNT_ID'), environment=os.environ.get('STANDARD_ENVIRONMENT', 'DEV'),
        region=os.environ.get('AWS_REGION'))
    if target is None:
        return None
    import boto3
    storage = open_store(boto3.client('dynamodb', region_name=target.region), target)
    plane = ControlPlane(connection, actor, tenant, company)
    return AdminContext(storage, actor, correlation, plane.permission), plane
