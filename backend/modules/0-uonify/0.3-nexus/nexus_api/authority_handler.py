import logging
from decimal import Decimal
from datetime import datetime
from uuid import UUID

from tenant_security.auth import resolve_auth
from tenant_security.http import HttpError
from standard_serverless.store import StorageConflict, StorageNotActive

from .repository import NexusRepository
from . import paypal_repository

LOGGER = logging.getLogger(__name__)
LOGGER.setLevel(logging.INFO)


def _rpc_value(value):
    if isinstance(value, Decimal):
        if not value.is_finite() or value != value.to_integral_value():
            raise StorageNotActive('NEXUS authority requires integer minor units and counters')
        return int(value)
    if isinstance(value, dict):
        return {key: _rpc_value(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_rpc_value(item) for item in value]
    return value


def _operation(command):
    if command.startswith('paypal_'):
        return paypal_repository.operation(command)
    if command == 'checkout_start':
        return 'integrations.payment.checkout.start'
    if command == 'checkout_attach':
        return 'integrations.payment.checkout.attach'
    if command == 'checkout_webhook':
        return 'integrations.payment.checkout.webhook'
    if command == 'checkout_status':
        return 'integrations.payment.checkout.read'
    if command in ('resolve', 'complete'):
        return 'integrations.provider_onboarding.complete'
    if command == 'connection':
        return 'integrations.provider_connection.read'
    if command == 'resume':
        return 'integrations.provider_connection.resume'
    if command in ('disconnect_context', 'disconnect'):
        return 'integrations.provider_connection.disconnect'
    return f'integrations.provider_onboarding.{command}'


def _header(event, name):
    return {k.lower(): v for k, v in (event.get('headers') or {}).items()}.get(name.lower())


def _claims(event):
    claims = event.get('requestContext', {}).get('authorizer', {}).get('jwt', {}).get('claims')
    if not isinstance(claims, dict) or not claims.get('iss') or not claims.get('sub'):
        raise ValueError('verified claims required')
    return claims


def _execute(repository, command, values):
    if command.startswith('paypal_'):
        return paypal_repository.execute(repository.connection, command, values)
    if command == 'checkout_webhook':
        return repository.checkout_webhook(values)
    if command == 'webhook':
        return repository.webhook(values['account_ref'], values['event_id'], values['event_type'],
                                  datetime.fromisoformat(values['created_at']), values)
    if command == 'checkout_start':
        claims = values.pop('_claims')
        UUID(values['order_id'])
        return repository.checkout_start(claims['iss'], claims['sub'], values['domain'],
                                         values['order_id'], values['idempotency_key'])
    if command == 'checkout_attach':
        UUID(values['attempt_id'])
        return repository.checkout_attach(values['attempt_id'], values['session_id'])
    if command == 'checkout_status':
        claims = values.pop('_claims'); UUID(values['order_id'])
        return repository.checkout_status(claims['iss'], claims['sub'], values['order_id'])
    company = values['company_id']; UUID(company)
    if command == 'start':
        return repository.start(company, values['provider'], values['mode'], values['state_hash'],
                                datetime.fromisoformat(values['expires_at']), values['idempotency_key'])
    if command == 'company':
        return repository.company(company)
    if command == 'connection':
        return repository.current_connection(company, values['provider'])
    if command == 'resume':
        return repository.resume(company, values['provider'], values['state_hash'],
                                 datetime.fromisoformat(values['expires_at']), values['idempotency_key'])
    if command == 'disconnect_context':
        return repository.disconnect_context(company, values['provider'])
    if command == 'disconnect':
        return repository.disconnect(company, values['provider'], values['version'], values['idempotency_key'])
    if command == 'action':
        UUID(values['attempt_id'])
        return repository.mark_action(company, values['attempt_id'], values['version'], values.get('account_ref'))
    if command == 'resolve':
        return repository.resolve(company, values['state_hash'])
    if command == 'complete':
        return repository.complete(company, values['state_hash'], values)
    raise ValueError('unsupported authority command')


def lambda_handler(payload, context):
    from standard_serverless.probe import storage_probe
    probe = storage_probe(payload, context)
    if probe is not None:
        return probe
    from tenant_security.db import db_connection
    try:
        event = payload['event']; command = payload['command']; values = payload['values']
        webhook = command in ('webhook', 'checkout_webhook') or command in {
            'paypal_event_' + action for action in paypal_repository.EVENTS}
        claims = None if webhook else _claims(event)
        tenant = None if webhook else _header(event, 'x-tenant-id')
        if not webhook: UUID(tenant or '')
        correlation = None if webhook else _header(event, 'x-correlation-id')
        operation = _operation(command)
        with db_connection(tenant_id=tenant, correlation_id=correlation, operation=operation) as connection:
            auth = None
            if not webhook:
                auth = resolve_auth(event, connection, verified_claims=claims)
                connection.execute("SELECT set_config('app.current_user_id',%s,true)", (str(auth.user_id),))
                if command in ('checkout_start', 'checkout_status') or command.startswith('paypal_payment_'):
                    values['_claims'] = claims
            from .standard_authority import dispatch
            selected, result = dispatch(connection, auth, tenant, command, values, event, claims, correlation)
            return {'ok': True, 'value': _rpc_value(result) if selected else _execute(NexusRepository(connection), command, values)}
    except (HttpError, StorageConflict, StorageNotActive, PermissionError) as error:
        code = (error.code if isinstance(error, HttpError) else 'conflict' if isinstance(error, StorageConflict)
                else 'forbidden' if isinstance(error, PermissionError) else 'provider_configuration_required')
        return {'ok': False, 'error': {'code': code, 'message': 'NEXUS operational request rejected'}}
    except Exception as error:
        LOGGER.exception('nexus_authority_failed command=%s sqlstate=%s', payload.get('command'), getattr(error, 'sqlstate', None))
        code = {'22023': 'invalid_request', '23505': 'conflict', '23514': 'invalid_state', '40001': 'stale_version',
                '42501': 'forbidden', 'P0002': 'not_found'}.get(
            getattr(error, 'sqlstate', None), 'authority_failed')
        return {'ok': False, 'error': {'code': code, 'message': 'NEXUS authority rejected the request'}}
