"""Resolve NEXUS operations through canonical bindings, never provider metadata."""
import os
from uuid import UUID, uuid4

from standard_serverless.admin import AdminContext
from standard_serverless.control_plane import operational_context
from standard_serverless.routing import open_store, registry_from_environment, target_from_rows
from standard_serverless.store import StorageNotActive
from tenant_security.http import HttpError

from .dynamo_stripe_checkout import DynamoStripeCheckoutAuthority
from .dynamo_stripe_connections import DynamoStripeConnections
from .repository import NexusRepository


def _storage(tenant, company, rows, registry):
    target = target_from_rows(tenant, company, rows, registry,
        account=os.environ.get('STANDARD_AWS_ACCOUNT_ID'),
        environment=os.environ.get('STANDARD_ENVIRONMENT', 'DEV'), region=os.environ.get('AWS_REGION'))
    if target is None:
        return None
    import boto3
    return open_store(boto3.client('dynamodb', region_name=target.region), target)


def _domain_storage(connection, tenant, domain, registry):
    rows = connection.execute('SELECT binding FROM plataforma.storefront_public_binding(%s) binding',
                              (domain,)).fetchall()
    if len(rows) != 1:
        if any(item.get('tenant_id') == tenant for item in registry.values() if isinstance(item, dict)):
            raise HttpError(404, 'Store domain unavailable', code='not_found')
        return None
    binding = rows[0]['binding']
    return _storage(tenant, str(binding['company_id']), [binding], registry)


def dispatch(connection, auth, tenant, command, values, event, claims, correlation):
    """Return (selected, result). The private connector has already verified webhook HMAC."""
    registry = registry_from_environment()
    mode = os.environ.get('NEXUS_STRIPE_MODE', 'test')
    if mode not in ('test', 'live'):
        raise StorageNotActive('Invalid authority Stripe environment')
    correlation = str(UUID(correlation)) if correlation else str(uuid4())
    webhook = command in ('webhook', 'checkout_webhook')
    if webhook:
        if type(values.get('livemode')) is not bool:
            raise HttpError(400, 'Stripe webhook environment required', code='invalid_request')
        event_mode = 'live' if values['livemode'] else 'test'
        rows = connection.execute(
            'SELECT binding FROM plataforma.standard_payment_account_binding(%s,%s) binding',
            (event_mode, values['account_ref'])).fetchall()
        if not rows:
            return False, None
        if event_mode != mode:
            raise HttpError(400, 'Stripe webhook environment differs', code='invalid_request')
        if len(rows) != 1:
            raise StorageNotActive('Ambiguous Stripe account ownership')
        binding = rows[0]['binding']
        storage = _storage(str(binding['tenant_id']), str(binding['company_id']), [binding], registry)
        if storage is None:
            raise StorageNotActive('Registered Stripe account lost its Standard binding')
        if command == 'checkout_webhook':
            authority = DynamoStripeCheckoutAuthority(storage, lambda *args: None, mode, correlation)
            return True, authority.checkout_webhook(values)
        connections = [row for row in storage.query('integraciones.proveedor_onboardings')
            if row.get('provider_account_ref') == values['account_ref']
            and row.get('environment', 'test') == mode and row['provider_code'] == 'STRIPE']
        if len(connections) != 1:
            raise HttpError(404, 'Stripe account not found', code='not_found')
        context = AdminContext(storage, connections[0]['initiated_by'], correlation, lambda *args: False)
        authority = DynamoStripeConnections(context, mode, None, lambda *args: None)
        from standard_serverless.timestamps import parse_instant
        return True, authority.webhook(values['account_ref'], values['event_id'], values['event_type'],
                                       parse_instant(values['created_at']), values)
    if command.startswith('checkout_'):
        domain = values.get('domain') or (event.get('queryStringParameters') or {}).get('domain')
        if not domain and command == 'checkout_attach':
            from tenant_security.http import parse_body
            domain = parse_body(event).get('domain')
        if domain:
            storage = _domain_storage(connection, tenant, domain, registry)
        else:
            # Compatibility for existing single-company storefront status clients.
            company = connection.execute('SELECT plataforma.catalog_operational_company() company').fetchone()['company']
            if company is None:
                if any(isinstance(item, dict) and item.get('tenant_id') == tenant for item in registry.values()):
                    raise StorageNotActive('Selected tenant lost its canonical company')
                return False, None
            selected = operational_context(connection, auth.user_id, tenant, str(company), correlation)
            storage = None if selected is None else selected[0].storage
        if storage is None:
            return False, None
        def actor(verified, expected_tenant, expected_company):
            if verified != claims or (expected_tenant, expected_company) != (tenant, storage.scope.company_id):
                raise PermissionError('Stripe customer identity context differs')
            return str(auth.user_id)
        authority = DynamoStripeCheckoutAuthority(storage, actor, mode, correlation)
        if command == 'checkout_start':
            return True, authority.checkout_start(claims, values['domain'], values['order_id'], values['idempotency_key'])
        if command == 'checkout_attach':
            return True, authority.checkout_attach(claims, values['attempt_id'], values['session_id'])
        if command == 'checkout_status':
            return True, authority.checkout_status(claims, values['order_id'])
        raise StorageNotActive('Unsupported Standard Stripe checkout command')
    company = values.get('company_id')
    if company is None:
        return False, None
    selected = operational_context(connection, auth.user_id, tenant, company, correlation)
    if selected is None:
        return False, None
    if command.startswith('paypal_') or values.get('provider', 'STRIPE') != 'STRIPE':
        raise StorageNotActive('Provider adapter is not ready for Standard')
    context = selected[0]
    def reserve(company, environment, account):
        connection.execute('SELECT plataforma.standard_payment_account_reserve(%s::uuid,%s,%s)',
                           (company, environment, account))
        # Ownership survives a subsequent operational conflict and is reusable
        # only by the same canonical company/resource set.
        connection.commit()
    authority = DynamoStripeConnections(context, mode, NexusRepository(connection).company, reserve)
    from .authority_handler import _execute
    return True, _execute(authority, command, dict(values))
