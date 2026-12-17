import json
import os
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch
from uuid import uuid4

from nexus_api import standard_authority as routing
from standard_serverless.store import StorageNotActive
from tenant_security.http import HttpError
from test_dynamo_stripe_checkout import Memory, TENANT, COMPANY, ACTOR, ORDER


class AuthorityRoutingTests(TestCase):
    def setUp(self):
        self.connection = Mock()
        self.auth = SimpleNamespace(user_id=ACTOR)
        self.claims = {'iss': 'https://issuer', 'sub': 'customer'}
        self.registry = {COMPANY: {'tenant_id': TENANT}}

    def call(self, command, values, event=None, auth=True):
        return routing.dispatch(self.connection, self.auth if auth else None, TENANT,
            command, values, event or {}, self.claims if auth else None, str(uuid4()))

    def test_legacy_company_keeps_sql_selection(self):
        with patch.object(routing, 'registry_from_environment', return_value={}), \
             patch.object(routing, 'operational_context', return_value=None):
            self.assertEqual(self.call('connection', {'company_id': COMPANY, 'provider': 'STRIPE'}),
                             (False, None))

    def test_standard_company_dispatches_to_dynamo_not_sql(self):
        context = Mock()
        with patch.object(routing, 'registry_from_environment', return_value=self.registry), \
             patch.object(routing, 'operational_context', return_value=(context, None)), \
             patch.object(routing, 'DynamoStripeConnections') as adapter:
            adapter.return_value.current_connection.return_value = {'status': 'CONNECTED'}
            selected, value = self.call('connection', {'company_id': COMPANY, 'provider': 'STRIPE'})
            self.assertTrue(selected)
            self.assertEqual(value['status'], 'CONNECTED')
            adapter.return_value.current_connection.assert_called_once_with(COMPANY, 'STRIPE')

    def test_unregistered_standard_binding_cannot_fall_back_to_sql(self):
        binding = {'tenant_id': TENANT, 'company_id': COMPANY, 'profile': 'STANDARD_SERVERLESS'}
        self.connection.execute.return_value.fetchall.return_value = [{'binding': binding}]
        with patch.object(routing, 'registry_from_environment', return_value={}):
            with self.assertRaises(StorageNotActive):
                self.call('checkout_start', {'domain': 'salascorreia.pt'})

    def test_checkout_attach_uses_original_domain_and_verified_customer(self):
        memory = Memory()
        with patch.object(routing, 'registry_from_environment', return_value=self.registry), \
             patch.object(routing, '_domain_storage', return_value=memory) as select, \
             patch.object(routing, 'DynamoStripeCheckoutAuthority') as adapter:
            self.call('checkout_attach', {'attempt_id': str(uuid4()), 'session_id': 'cs_test_fixture'},
                      {'body': json.dumps({'domain': 'salascorreia.pt'})})
            self.assertEqual(select.call_args.args[2], 'salascorreia.pt')
            resolver = adapter.call_args.args[1]
            self.assertEqual(resolver(self.claims, TENANT, COMPANY), ACTOR)
            with self.assertRaises(PermissionError):
                resolver({'sub': 'foreign'}, TENANT, COMPANY)

    def test_status_domain_selects_customer_store(self):
        with patch.object(routing, 'registry_from_environment', return_value=self.registry), \
             patch.object(routing, '_domain_storage', return_value=Memory()) as select, \
             patch.object(routing, 'DynamoStripeCheckoutAuthority') as adapter:
            self.call('checkout_status', {'order_id': ORDER},
                      {'queryStringParameters': {'domain': 'salascorreia.pt'}})
            self.assertEqual(select.call_args.args[2], 'salascorreia.pt')
            adapter.return_value.checkout_status.assert_called_once_with(self.claims, ORDER)

    def test_webhook_uses_registered_account_and_mode_without_browser_tenant(self):
        binding = {'tenant_id': TENANT, 'company_id': COMPANY}
        self.connection.execute.return_value.fetchall.return_value = [{'binding': binding}]
        with patch.object(routing, 'registry_from_environment', return_value=self.registry), \
             patch.object(routing, '_storage', return_value=Memory()) as select, \
             patch.object(routing, 'DynamoStripeCheckoutAuthority') as adapter, \
             patch.dict(os.environ, {'NEXUS_STRIPE_MODE': 'live'}):
            self.call('checkout_webhook', {'account_ref': 'acct_registered', 'livemode': True}, auth=False)
            self.connection.execute.assert_called_once_with(
                'SELECT binding FROM plataforma.standard_payment_account_binding(%s,%s) binding',
                ('live', 'acct_registered'))
            self.assertEqual(select.call_args.args[:2], (TENANT, COMPANY))
            adapter.return_value.checkout_webhook.assert_called_once()

    def test_standard_webhook_mode_mismatch_rejected_before_storage_access(self):
        self.connection.execute.return_value.fetchall.return_value = [
            {'binding': {'tenant_id': TENANT, 'company_id': COMPANY}}]
        with patch.object(routing, 'registry_from_environment', return_value=self.registry), \
             patch.object(routing, '_storage') as storage, \
             patch.dict(os.environ, {'NEXUS_STRIPE_MODE': 'live'}):
            with self.assertRaises(HttpError):
                self.call('checkout_webhook', {'livemode': False, 'account_ref': 'acct_fixture'}, auth=False)
            storage.assert_not_called()

    def test_known_account_cannot_return_to_sql_after_binding_disappears(self):
        binding = {'tenant_id': TENANT, 'company_id': COMPANY}
        self.connection.execute.return_value.fetchall.return_value = [{'binding': binding}]
        with patch.object(routing, 'registry_from_environment', return_value=self.registry), \
             patch.object(routing, '_storage', return_value=None), \
             patch.dict(os.environ, {'NEXUS_STRIPE_MODE': 'test'}):
            with self.assertRaises(StorageNotActive):
                self.call('checkout_webhook', {'livemode': False, 'account_ref': 'acct_fixture'}, auth=False)

    def test_legacy_webhooks_fall_back_only_after_canonical_account_lookup(self):
        self.connection.execute.return_value.fetchall.return_value = []
        with patch.object(routing, 'registry_from_environment', return_value={}):
            self.assertEqual(self.call('checkout_webhook', {'livemode': False,
                'account_ref': 'acct_fixture'}, auth=False), (False, None))
        self.connection.execute.assert_called_once()

    def test_legacy_live_webhook_does_not_depend_on_unconfigured_standard_mode(self):
        self.connection.execute.return_value.fetchall.return_value = []
        with patch.object(routing, 'registry_from_environment', return_value={}), \
             patch.dict(os.environ, {'NEXUS_STRIPE_MODE': 'test'}):
            self.assertEqual(self.call('checkout_webhook', {'livemode': True,
                'account_ref': 'acct_legacy'}, auth=False), (False, None))
        self.assertEqual(self.connection.execute.call_args.args[1], ('live', 'acct_legacy'))

    def test_lost_registry_never_reopens_sql_for_a_known_standard_account(self):
        binding = {'tenant_id': TENANT, 'company_id': COMPANY, 'profile': 'STANDARD_SERVERLESS'}
        self.connection.execute.return_value.fetchall.return_value = [{'binding': binding}]
        with patch.object(routing, 'registry_from_environment', return_value={}):
            with self.assertRaises(StorageNotActive):
                self.call('checkout_webhook', {'livemode': False, 'account_ref': 'acct_fixture'}, auth=False)

    def test_rpc_serialization_preserves_integer_minor_units_and_versions(self):
        from decimal import Decimal
        from nexus_api.authority_handler import _rpc_value
        result = _rpc_value({'amount_minor': Decimal('9007199254740993'), 'version': Decimal('2')})
        self.assertEqual(result['amount_minor'], 9007199254740993)
        self.assertEqual(json.loads(json.dumps(result)), result)
        with self.assertRaises(StorageNotActive):
            _rpc_value({'amount_minor': Decimal('1.5')})
