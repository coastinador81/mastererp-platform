import logging
from datetime import datetime
from uuid import UUID

from tenant_security.auth import resolve_auth

from .repository import NexusRepository

LOGGER = logging.getLogger(__name__)
LOGGER.setLevel(logging.INFO)


def _header(event, name):
    return {k.lower(): v for k, v in (event.get('headers') or {}).items()}.get(name.lower())


def _claims(event):
    claims = event.get('requestContext', {}).get('authorizer', {}).get('jwt', {}).get('claims')
    if not isinstance(claims, dict) or not claims.get('iss') or not claims.get('sub'):
        raise ValueError('verified claims required')
    return claims


def _execute(repository, command, values):
    company = values['company_id']; UUID(company)
    if command == 'start':
        return repository.start(company, values['provider'], values['mode'], values['state_hash'],
                                datetime.fromisoformat(values['expires_at']), values['idempotency_key'])
    if command == 'company':
        return repository.company(company)
    if command == 'action':
        UUID(values['attempt_id'])
        return repository.mark_action(company, values['attempt_id'], values['version'], values.get('account_ref'))
    raise ValueError('unsupported authority command')


def lambda_handler(payload, context):
    from tenant_security.db import db_connection
    try:
        event = payload['event']; command = payload['command']; values = payload['values']
        claims = _claims(event); tenant = _header(event, 'x-tenant-id'); UUID(tenant or '')
        correlation = _header(event, 'x-correlation-id')
        operation = 'integrations.provider_onboarding.action' if command == 'action' else 'integrations.provider_onboarding.start'
        with db_connection(tenant_id=tenant, correlation_id=correlation, operation=operation) as connection:
            auth = resolve_auth(event, connection, verified_claims=claims)
            connection.execute("SELECT set_config('app.current_user_id',%s,true)", (str(auth.user_id),))
            return {'ok': True, 'value': _execute(NexusRepository(connection), command, values)}
    except Exception as error:
        LOGGER.exception('nexus_authority_failed command=%s sqlstate=%s', payload.get('command'), getattr(error, 'sqlstate', None))
        code = {'23505': 'conflict', '40001': 'stale_version', '42501': 'forbidden', 'P0002': 'not_found'}.get(
            getattr(error, 'sqlstate', None), 'authority_failed')
        return {'ok': False, 'error': {'code': code, 'message': 'NEXUS authority rejected the request'}}
