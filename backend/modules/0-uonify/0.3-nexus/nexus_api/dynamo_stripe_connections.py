"""Stripe connection state in the company-bound Standard operational store."""
from copy import deepcopy
from datetime import datetime, timezone
import re
from uuid import UUID, uuid4

from standard_serverless.commands import Command
from standard_serverless.store import Mutation, StorageConflict, StorageNotActive
from standard_serverless.timestamps import parse_instant
from tenant_security.http import HttpError


TABLE = 'integraciones.proveedor_onboardings'


def verified_methods(status, fallback):
    methods = status.get('payment_methods', fallback)
    if not isinstance(methods, list) or len(methods) > 32:
        raise HttpError(400, 'Invalid detected Stripe methods', code='invalid_request')
    codes = set()
    for item in methods:
        if (not isinstance(item, dict) or set(item) != {'code', 'label', 'settlement'}
                or not isinstance(item['code'], str) or not re.fullmatch('[a-z][a-z0-9_]{1,63}', item['code'])
                or not isinstance(item['label'], str) or not 1 <= len(item['label']) <= 80
                or item['settlement'] not in ('synchronous', 'asynchronous') or item['code'] in codes):
            raise HttpError(400, 'Invalid detected Stripe methods', code='invalid_request')
        codes.add(item['code'])
    return deepcopy(methods)


class DynamoStripeConnections:
    def __init__(self, context, environment, company_reader, reserve_account):
        if environment not in ('test', 'live') or not callable(reserve_account):
            raise StorageNotActive('Verified Stripe environment and account registry required')
        self.context, self.storage = context, context.storage
        self.environment, self.company_reader, self.reserve_account = environment, company_reader, reserve_account

    def authorize(self, company):
        if str(company) != self.storage.scope.company_id:
            raise PermissionError('Company outside operational scope')
        self.context.require('uonify.core', 'uonify.connections.manage')

    def rows(self):
        return [row for row in self.storage.query(TABLE) if row['provider_code'] == 'STRIPE'
                and row.get('environment', 'test') == self.environment]

    def latest(self):
        key = {'provider_code': 'STRIPE', 'environment': self.environment}
        index = self.storage.get('runtime.provider_latest', key)
        if index is not None:
            row = self.storage.get(TABLE, {'id': index['onboarding_id']})
            if row is None or row['provider_code'] != 'STRIPE' or row.get('environment', 'test') != self.environment:
                raise StorageConflict('Stripe latest connection is unavailable')
            return row
        return max(self.rows(), key=lambda row: (parse_instant(row['created_at']), row['id']), default=None)

    def required(self):
        row = self.latest()
        if row is None:
            raise HttpError(404, 'Stripe connection not found', code='not_found')
        return row

    def audit(self, row, operation):
        identifier = str(uuid4())
        return Mutation('auditoria.events', {'id': identifier}, None,
            {'id': identifier, 'tenant_id': self.storage.scope.tenant_id,
             'actor_user_id': self.context.actor_id, 'module_code': '0.3-nexus',
             'entity_type': 'provider_onboarding', 'entity_id': row['id'], 'action': operation,
             'correlation_id': self.context.correlation_id, 'metadata': {'provider_code': 'STRIPE',
                'company_id': self.storage.scope.company_id, 'environment': self.environment},
             'created_at': datetime.now(timezone.utc).isoformat()})

    def commit(self, before, after, operation, extra=()):
        key = {'provider_code': 'STRIPE', 'environment': self.environment}
        index = self.storage.get('runtime.provider_latest', key)
        latest = self.latest()
        if latest is None or index is not None and index['onboarding_id'] != latest['id']:
            raise StorageConflict('Provider latest index changed')
        after_index = index if index is not None else {**key, 'onboarding_id': latest['id']}
        self.context.transact([Mutation(TABLE, {'id': after['id']}, before, after),
            Mutation('runtime.provider_latest', key, index, after_index),
            self.audit(after, operation), *extra])

    def view(self, row, fields=()):
        return {'attempt_id': row['id'], 'connection_ref': row['connection_ref'],
                'provider_code': 'stripe', 'setup_mode': row['setup_mode'],
                'status': row['status'], 'version': row['version'],
                **{key: deepcopy(row.get(key)) for key in fields}}

    def company(self, company):
        self.authorize(company)
        return self.company_reader(company)

    def current_connection(self, company, provider):
        self.authorize(company)
        if provider != 'STRIPE':
            raise StorageNotActive('Provider adapter is unavailable')
        row = self.latest()
        if row is None:
            return {'provider_code': 'stripe', 'status': 'DISCONNECTED'}
        result = self.view(row, ('charges_enabled', 'payouts_enabled', 'details_submitted',
            'requirements_due_count', 'updated_at', 'disconnected_at'))
        result.pop('attempt_id')
        result['status'] = 'ACTION_REQUIRED' if row['status'] == 'STARTED' else row['status']
        result['account_last4'] = (row.get('provider_account_ref') or '')[-4:] or None
        return result

    def state(self, digest, expires, key):
        now = datetime.now(timezone.utc)
        if (not isinstance(digest, str) or not re.fullmatch('[0-9a-f]{64}', digest)
                or not isinstance(key, str) or not 8 <= len(key.strip()) <= 128
                or not 120 <= (expires - now).total_seconds() <= 1800):
            raise HttpError(400, 'Invalid Stripe connection state', code='invalid_request')

    def start(self, company, provider, mode, digest, expires, key):
        self.authorize(company)
        self.state(digest, expires, key)
        if provider != 'STRIPE' or mode not in ('CONNECT_EXISTING', 'CREATE_NEW'):
            raise HttpError(400, 'Invalid Stripe setup mode', code='invalid_request')
        command = Command(self.storage, self.context.actor_id, 'integrations.provider_onboarding.start',
                          key, {'company': company, 'provider': provider, 'mode': mode,
                                'environment': self.environment}, key_limit=128)
        replay, result = command.replay()
        if replay:
            return result
        if any(row['state_hash'] == digest for row in self.rows()):
            raise StorageConflict('Stripe state already used')
        identifier, stamp = str(uuid4()), datetime.now(timezone.utc).isoformat()
        row = {'id': identifier, 'tenant_id': self.storage.scope.tenant_id, 'empresa_id': company,
            'provider_code': 'STRIPE', 'setup_mode': mode, 'connection_ref': 'connection.stripe.' + identifier,
            'state_hash': digest, 'status': 'STARTED', 'provider_account_ref': None, 'version': 1,
            'expires_at': expires.isoformat(), 'initiated_by': self.context.actor_id,
            'created_at': stamp, 'updated_at': stamp, 'charges_enabled': False, 'payouts_enabled': False,
            'details_submitted': False, 'requirements_due_count': 0, 'payment_methods': [],
            'completed_at': None, 'last_provider_event_at': None, 'disconnected_at': None,
            'disconnected_by': None, 'environment': self.environment}
        result = {**self.view(row), 'action': None}
        latest = self.latest()
        index_key = {'provider_code': 'STRIPE', 'environment': self.environment}
        index = self.storage.get('runtime.provider_latest', index_key)
        if index is not None and (latest is None or index['onboarding_id'] != latest['id']):
            raise StorageConflict('Provider latest index differs')
        state_key = {'environment': self.environment, 'state_hash': digest}
        self.context.transact([Mutation(TABLE, {'id': identifier}, None, row),
            Mutation('runtime.provider_latest', index_key, index, {**index_key, 'onboarding_id': identifier}),
            Mutation('runtime.provider_states', state_key, None, {**state_key, 'onboarding_id': identifier}),
            command.mutation(identifier, result), self.audit(row, command.operation)])
        return result

    def webhook(self, account, event_id, event_type, created, status):
        if (type(status.get('livemode')) is not bool or status['livemode'] != (self.environment == 'live')
                or not isinstance(event_id, str) or not 8 <= len(event_id) <= 200
                or not isinstance(event_type, str) or not 3 <= len(event_type) <= 160
                or any(type(status.get(key)) is not bool for key in
                       ('charges_enabled', 'payouts_enabled', 'details_submitted'))
                or type(status.get('requirements_due_count')) is not int
                or status['requirements_due_count'] < 0):
            raise HttpError(400, 'Invalid Stripe connection event', code='invalid_request')
        matches = [row for row in self.rows() if row.get('provider_account_ref') == account]
        if len(matches) != 1:
            raise HttpError(404, 'Stripe account not found', code='not_found')
        row = matches[0]
        if row['status'] == 'DISCONNECTED':
            return {'received': True, 'duplicate_or_stale': False,
                    'ignored_disconnected': True, 'status': 'DISCONNECTED'}
        key = {'provider_code': 'STRIPE', 'provider_event_id': event_id}
        existing = self.storage.get('integraciones.proveedor_eventos_recibidos', key)
        if existing is not None:
            if (existing['onboarding_id'] != row['id'] or existing.get('environment', 'test') != self.environment
                    or existing['event_type'] != event_type
                    or parse_instant(existing['provider_created_at']) != created):
                raise StorageConflict('Provider event replay differs')
            return {'received': True, 'duplicate_or_stale': True}
        stamp = datetime.now(timezone.utc).isoformat()
        ledger = Mutation('integraciones.proveedor_eventos_recibidos', key, None,
            {**key, 'tenant_id': self.storage.scope.tenant_id, 'onboarding_id': row['id'],
             'event_type': event_type, 'provider_created_at': created.isoformat(),
             'received_at': stamp, 'environment': self.environment})
        stale = row.get('last_provider_event_at') is not None and created < parse_instant(row['last_provider_event_at'])
        if stale:
            self.context.transact([ledger, Mutation(TABLE, {'id': row['id']}, row, row)])
            return {'received': True, 'duplicate_or_stale': True}
        connected = status['charges_enabled']
        updated = {**row, **{key: status[key] for key in ('charges_enabled', 'payouts_enabled',
            'details_submitted', 'requirements_due_count')}, 'status': 'CONNECTED' if connected else 'ACTION_REQUIRED',
            'last_provider_event_at': created.isoformat(), 'updated_at': stamp, 'version': row['version'] + 1,
            'completed_at': (row.get('completed_at') or stamp) if connected else None,
            'payment_methods': verified_methods(status, row.get('payment_methods', []))}
        self.commit(row, updated, 'integrations.provider_onboarding.webhook', [ledger])
        return {'received': True, 'duplicate_or_stale': False, 'status': updated['status']}

    def claim_account(self, company, row, account):
        if not isinstance(account, str) or not re.fullmatch('acct_[A-Za-z0-9_]{3,195}', account):
            raise HttpError(400, 'Invalid Stripe account', code='invalid_request')
        if row.get('provider_account_ref') not in (None, account):
            raise StorageConflict('Stripe account differs')
        if any(other['id'] != row['id'] and other.get('provider_account_ref') == account for other in self.rows()):
            raise StorageConflict('Stripe account already connected')
        self.reserve_account(company, self.environment, account)

    def mark_action(self, company, identifier, version, account):
        self.authorize(company)
        row = self.storage.get(TABLE, {'id': str(UUID(identifier))})
        if row is None or row.get('environment', 'test') != self.environment:
            raise HttpError(404, 'Stripe connection not found', code='not_found')
        if row['status'] == 'ACTION_REQUIRED' and row.get('provider_account_ref') == account:
            return {**self.view(row), 'action': None}
        if row['version'] != version or row['status'] != 'STARTED' or parse_instant(row['expires_at']) <= datetime.now(timezone.utc):
            raise StorageConflict('Stripe connection changed or expired')
        if account is not None:
            self.claim_account(company, row, account)
        updated = {**row, 'provider_account_ref': account, 'status': 'ACTION_REQUIRED',
                   'version': row['version'] + 1, 'updated_at': datetime.now(timezone.utc).isoformat()}
        self.commit(row, updated, 'integrations.provider_onboarding.action')
        return {**self.view(updated), 'action': None}

    def resolve(self, company, digest):
        self.authorize(company)
        rows = [row for row in self.rows() if row['state_hash'] == digest]
        if len(rows) != 1:
            raise HttpError(404, 'Stripe state not found', code='not_found')
        row = rows[0]
        if row['status'] not in ('ACTION_REQUIRED', 'CONNECTED') or (
                row['status'] != 'CONNECTED' and parse_instant(row['expires_at']) <= datetime.now(timezone.utc)):
            raise StorageConflict('Stripe state is expired or unavailable')
        return self.view(row, ('provider_account_ref', 'charges_enabled', 'payouts_enabled',
                              'details_submitted', 'requirements_due_count'))

    def complete(self, company, digest, status):
        self.resolve(company, digest)
        row = next(row for row in self.rows() if row['state_hash'] == digest)
        if any(type(status.get(key)) is not bool for key in ('charges_enabled', 'payouts_enabled', 'details_submitted')) or (
                type(status.get('requirements_due_count')) is not int or status['requirements_due_count'] < 0):
            raise HttpError(400, 'Invalid Stripe account status', code='invalid_request')
        methods = verified_methods(status, row.get('payment_methods', []))
        self.claim_account(company, row, status.get('account_ref'))
        if row['status'] == 'CONNECTED':
            if methods != row.get('payment_methods', []):
                updated = {**row, 'payment_methods': methods, 'version': row['version'] + 1,
                           'updated_at': datetime.now(timezone.utc).isoformat()}
                self.commit(row, updated, 'integrations.provider_onboarding.complete')
                row = updated
            return self.view(row, ('charges_enabled', 'payouts_enabled', 'details_submitted', 'requirements_due_count'))
        stamp = datetime.now(timezone.utc).isoformat()
        updated = {**row, **{key: status[key] for key in ('charges_enabled', 'payouts_enabled',
            'details_submitted', 'requirements_due_count')}, 'provider_account_ref': status['account_ref'],
            'status': 'CONNECTED' if status['charges_enabled'] else 'ACTION_REQUIRED',
            'payment_methods': methods,
            'completed_at': stamp if status['charges_enabled'] else None,
            'version': row['version'] + 1, 'updated_at': stamp}
        self.commit(row, updated, 'integrations.provider_onboarding.complete')
        return self.view(updated, ('charges_enabled', 'payouts_enabled', 'details_submitted', 'requirements_due_count'))

    def disconnect_context(self, company, provider):
        self.authorize(company)
        if provider != 'STRIPE':
            raise StorageNotActive('Provider adapter is unavailable')
        return self.view(self.required(), ('provider_account_ref',))

    def disconnect(self, company, provider, version, key):
        self.disconnect_context(company, provider)
        if not isinstance(key, str) or not 8 <= len(key.strip()) <= 128:
            raise HttpError(400, 'Invalid disconnect key', code='invalid_request')
        row = self.required()
        if row['status'] == 'DISCONNECTED':
            return self.view(row, ('updated_at',))
        if row['version'] != version:
            raise StorageConflict('Stripe connection changed')
        stamp = datetime.now(timezone.utc).isoformat()
        updated = {**row, 'status': 'DISCONNECTED', 'charges_enabled': False, 'payouts_enabled': False,
                   'requirements_due_count': 0, 'disconnected_at': stamp,
                   'disconnected_by': self.context.actor_id, 'updated_at': stamp, 'version': row['version'] + 1}
        self.commit(row, updated, 'integrations.provider_connection.disconnect')
        return self.view(updated, ('updated_at',))

    def resume(self, company, provider, digest, expires, key):
        self.disconnect_context(company, provider)
        self.state(digest, expires, key)
        row = self.required()
        if row['setup_mode'] != 'CREATE_NEW' or not row.get('provider_account_ref') or row['status'] not in (
                'ACTION_REQUIRED', 'EXPIRED', 'ERROR'):
            raise StorageConflict('Stripe connection is not resumable')
        command = Command(self.storage, self.context.actor_id, 'integrations.provider_connection.resume', key,
            {'company': company, 'environment': self.environment, 'state_hash': digest}, key_limit=128)
        replay, result = command.replay()
        if replay:
            return result
        if any(other['id'] != row['id'] and other['state_hash'] == digest for other in self.rows()):
            raise StorageConflict('Stripe state already used')
        updated = {**row, 'state_hash': digest, 'expires_at': expires.isoformat(), 'status': 'ACTION_REQUIRED',
                   'updated_at': datetime.now(timezone.utc).isoformat(), 'version': row['version'] + 1}
        state_key = {'environment': self.environment, 'state_hash': digest}
        result = self.view(updated, ('provider_account_ref',))
        self.commit(row, updated, command.operation, [command.mutation(row['id'], result),
            Mutation('runtime.provider_states', state_key, None, {**state_key, 'onboarding_id': row['id']})])
        return result
