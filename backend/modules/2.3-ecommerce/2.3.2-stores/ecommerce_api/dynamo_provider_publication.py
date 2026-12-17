"""Validate Stripe publication against the same connection snapshot as checkout."""
import os
from standard_serverless.store import Mutation, StorageConflict, StorageNotActive
from standard_serverless.timestamps import parse_instant
from tenant_security.http import HttpError


def current_connections(storage):
    mode = os.environ.get('NEXUS_STRIPE_MODE', 'test')
    if mode not in ('test', 'live'):
        raise StorageNotActive('Invalid Stripe publication environment')
    latest = {}
    for row in storage.query('integraciones.proveedor_onboardings'):
        if (row['tenant_id'] != storage.scope.tenant_id or row['empresa_id'] != storage.scope.company_id
                or row.get('environment', 'test') != mode):
            continue
        code = row['provider_code']
        previous = latest.get(code)
        if previous is None or (parse_instant(row['created_at']), row['id']) > (
                parse_instant(previous['created_at']), previous['id']):
            latest[code] = row
    for code in list(latest):
        index = storage.get('runtime.provider_latest', {'provider_code': code, 'environment': mode})
        if index is not None:
            row = storage.get('integraciones.proveedor_onboardings', {'id': index['onboarding_id']})
            if row is None or row['provider_code'] != code or row.get('environment', 'test') != mode:
                raise StorageConflict('Provider latest connection is unavailable')
            latest[code] = row
    return mode, latest


def validate(storage, configuration):
    providers = configuration.get('paymentProviders', {})
    if not isinstance(providers, dict) or set(providers) - {'stripe'}:
        raise HttpError(400, 'Unsupported Standard provider publication', code='invalid_request')
    if not providers:
        return []
    mode, connections = current_connections(storage)
    config = providers['stripe']
    if (not isinstance(config, dict) or set(config) - {'enabled', 'methods'}
            or type(config.get('enabled')) is not bool):
        raise HttpError(400, 'Invalid Stripe publication configuration', code='invalid_request')
    connection = connections.get('STRIPE')
    available = {item['code'] for item in (connection or {}).get('payment_methods', [])}
    methods = config.get('methods')
    if methods is not None and (not isinstance(methods, dict) or set(methods) - available
            or any(type(value) is not bool for value in methods.values())):
        raise HttpError(400, 'Stripe methods were not detected for this account', code='invalid_request')
    if config['enabled']:
        if not connection or connection['status'] != 'CONNECTED' or connection['charges_enabled'] is not True:
            raise StorageConflict('Stripe connection is not ready to accept payments')
        if methods is not None and not any(methods.values()):
            raise HttpError(400, 'Select an available Stripe payment method', code='invalid_request')
    key = {'provider_code': 'STRIPE', 'environment': mode}
    index = storage.get('runtime.provider_latest', key)
    if index is not None and (not connection or index['onboarding_id'] != connection['id']):
        raise StorageConflict('Stripe connection changed')
    guards = [Mutation('runtime.provider_latest', key, index, index)]
    if connection:
        guards.append(Mutation('integraciones.proveedor_onboardings', {'id': connection['id']},
                               connection, connection))
    return guards
