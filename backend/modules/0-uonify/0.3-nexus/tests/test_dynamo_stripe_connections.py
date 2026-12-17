from datetime import datetime, timedelta, timezone
from unittest import TestCase
from unittest.mock import Mock
from uuid import uuid4

from standard_serverless.admin import AdminContext
from standard_serverless.store import StorageConflict
from tenant_security.http import HttpError
from nexus_api.dynamo_stripe_connections import DynamoStripeConnections, TABLE
from test_dynamo_stripe_checkout import Memory, COMPANY, ACTOR


class StripeConnectionTests(TestCase):
    def setUp(self):
        self.storage = Memory()
        self.storage.rows[TABLE] = []
        self.permission = Mock(return_value=True)
        self.context = AdminContext(self.storage, ACTOR, str(uuid4()), self.permission)
        self.reserve = Mock()
        self.authority = DynamoStripeConnections(self.context, 'test', Mock(return_value={}), self.reserve)

    def start(self, key='connection-fixture', digest='a' * 64):
        return self.authority.start(COMPANY, 'STRIPE', 'CREATE_NEW', digest,
                                    datetime.now(timezone.utc) + timedelta(minutes=15), key)

    def action(self):
        started = self.start()
        return self.authority.mark_action(COMPANY, started['attempt_id'], started['version'], 'acct_fixture')

    def complete(self):
        self.action()
        status = {'account_ref': 'acct_fixture', 'charges_enabled': True,
                  'payouts_enabled': True, 'details_submitted': True, 'requirements_due_count': 0,
                  'payment_methods': [{'code': 'card', 'label': 'Card', 'settlement': 'synchronous'}]}
        return self.authority.complete(COMPANY, 'a' * 64, status)

    def test_start_replay_is_atomic_and_actor_bound(self):
        result = self.start()
        self.assertEqual(self.start(), result)
        self.assertEqual(len(self.storage.rows[TABLE]), 1)
        self.assertEqual(len(self.storage.commits), 1)
        other = AdminContext(self.storage, str(uuid4()), str(uuid4()), lambda *args: True)
        self.authority.context = other
        with self.assertRaises(StorageConflict):
            self.start()

    def test_permission_and_foreign_company_rejected_before_write(self):
        self.permission.return_value = False
        with self.assertRaises(PermissionError):
            self.start()
        self.assertEqual(self.storage.commits, [])
        with self.assertRaises(PermissionError):
            self.authority.current_connection(str(uuid4()), 'STRIPE')

    def test_account_ownership_checked_before_operational_commit(self):
        started = self.start()
        self.reserve.side_effect = PermissionError('another company owns account')
        with self.assertRaises(PermissionError):
            self.authority.mark_action(COMPANY, started['attempt_id'], 1, 'acct_fixture')
        self.assertEqual(self.storage.rows[TABLE][0]['status'], 'STARTED')

    def test_complete_public_read_and_disconnect(self):
        completed = self.complete()
        self.assertEqual(completed['status'], 'CONNECTED')
        self.reserve.assert_called_with(COMPANY, 'test', 'acct_fixture')
        current = self.authority.current_connection(COMPANY, 'STRIPE')
        self.assertEqual(current['account_last4'], 'ture')
        self.assertNotIn('provider_account_ref', current)
        self.assertNotIn('state_hash', current)
        disconnected = self.authority.disconnect(COMPANY, 'STRIPE', completed['version'], 'disconnect-fixture')
        self.assertEqual(disconnected['status'], 'DISCONNECTED')
        self.assertFalse(self.storage.rows[TABLE][0]['charges_enabled'])

    def test_live_does_not_reinterpret_imported_or_test_connections(self):
        self.complete()
        self.storage.rows[TABLE][0].pop('environment')
        self.authority.environment = 'live'
        self.assertEqual(self.authority.current_connection(COMPANY, 'STRIPE')['status'], 'DISCONNECTED')

    def test_stale_version_and_conflicting_transaction_do_not_partially_update(self):
        started = self.start()
        with self.assertRaises(StorageConflict):
            self.authority.mark_action(COMPANY, started['attempt_id'], 5, 'acct_fixture')
        self.storage.fail = True
        with self.assertRaises(StorageConflict):
            self.authority.mark_action(COMPANY, started['attempt_id'], 1, 'acct_fixture')
        self.assertEqual(self.storage.rows[TABLE][0]['status'], 'STARTED')

    def test_resume_replay_keeps_one_audit_and_new_state(self):
        self.action()
        first = self.authority.resume(COMPANY, 'STRIPE', 'b' * 64,
            datetime.now(timezone.utc) + timedelta(minutes=15), 'resume-fixture')
        count = len(self.storage.commits)
        replay = self.authority.resume(COMPANY, 'STRIPE', 'b' * 64,
            datetime.now(timezone.utc) + timedelta(minutes=15), 'resume-fixture')
        self.assertEqual(first, replay)
        self.assertEqual(count, len(self.storage.commits))

    def event(self):
        return {'livemode': False, 'charges_enabled': False, 'payouts_enabled': False,
                'details_submitted': True, 'requirements_due_count': 1}

    def test_verified_event_is_atomic_deduplicated_and_cannot_resurrect_disconnect(self):
        self.complete()
        created = datetime.now(timezone.utc)
        result = self.authority.webhook('acct_fixture', 'evt_fixture_1', 'account.updated', created, self.event())
        self.assertEqual(result['status'], 'ACTION_REQUIRED')
        replay = self.authority.webhook('acct_fixture', 'evt_fixture_1', 'account.updated', created, self.event())
        self.assertTrue(replay['duplicate_or_stale'])
        row = self.storage.rows[TABLE][0]
        self.authority.disconnect(COMPANY, 'STRIPE', row['version'], 'disconnect-fixture')
        result = self.authority.webhook('acct_fixture', 'evt_fixture_2', 'account.updated', created, self.event())
        self.assertTrue(result['ignored_disconnected'])

    def test_webhook_mode_mismatch_does_not_write(self):
        self.complete()
        count = len(self.storage.commits)
        with self.assertRaises(Exception):
            self.authority.webhook('acct_fixture', 'evt_live_event', 'account.updated',
                                   datetime.now(timezone.utc), {**self.event(), 'livemode': True})
        self.assertEqual(count, len(self.storage.commits))

    def test_latest_index_is_authoritative_despite_lambda_clock_skew(self):
        self.complete()
        newer = self.start('second-connection-key', 'b' * 64)
        row = next(row for row in self.storage.rows[TABLE] if row['id'] == newer['attempt_id'])
        row['created_at'] = '2020-01-01T00:00:00+00:00'
        self.assertEqual(self.authority.latest()['id'], newer['attempt_id'])

    def test_older_account_event_preserves_the_current_connection_pointer(self):
        self.complete()
        newer = self.start('second-connection-key', 'b' * 64)
        self.authority.webhook('acct_fixture', 'evt_old_account', 'account.updated',
                               datetime.now(timezone.utc), self.event())
        self.assertEqual(self.authority.latest()['id'], newer['attempt_id'])
        older = next(row for row in self.storage.rows[TABLE] if row.get('provider_account_ref') == 'acct_fixture')
        self.assertFalse(older['charges_enabled'])

    def test_invalid_detected_methods_do_not_reserve_account_or_write(self):
        self.action()
        self.reserve.reset_mock()
        count = len(self.storage.commits)
        with self.assertRaises(HttpError):
            self.authority.complete(COMPANY, 'a' * 64, {
                'account_ref': 'acct_fixture', 'charges_enabled': True, 'payouts_enabled': True,
                'details_submitted': True, 'requirements_due_count': 0,
                'payment_methods': [{'code': 'card', 'label': 'Card',
                    'settlement': 'synchronous', 'extra_field': 'must-not-store'}]})
        self.reserve.assert_not_called()
        self.assertEqual(count, len(self.storage.commits))
