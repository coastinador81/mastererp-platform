from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from standard_serverless.store import StorageConflict
from tenant_security.http import HttpError

from ecommerce_api.dynamo_store_directory import StoreDirectory
from ecommerce_api.dynamo_provider_publication import validate


class ProviderPublicationTests(unittest.TestCase):
    def directory(self, rows):
        storage = Mock()
        storage.scope = SimpleNamespace(tenant_id='tenant', company_id='company')
        storage.query.return_value = rows
        storage.get.return_value = None
        context = Mock(storage=storage)
        return StoreDirectory(context, Mock(), str.casefold), context

    def row(self):
        return dict(id='id', tenant_id='tenant', empresa_id='company', provider_code='STRIPE',
                    status='CONNECTED', charges_enabled=True, payouts_enabled=True,
                    requirements_due_count=0, created_at='2026-12-17T01:00:00+00:00',
                    updated_at='2026-12-17T01:00:00+00:00',
                    payment_methods=[{'code': 'card', 'settlement': 'synchronous'}],
                    provider_account_ref='private-account')

    def test_no_provider_does_not_fall_back_to_sql(self):
        directory, context = self.directory([])
        self.assertEqual(directory.payment_providers('company'), [])
        context.require.assert_called_once_with('digital_sales.ecommerce', 'digital_sales.ecommerce.read')
        context.storage.query.assert_called_once_with('integraciones.proveedor_onboardings')

    def test_latest_connection_and_public_projection(self):
        old = self.row()
        new = {**old, 'id': 'new', 'status': 'ACTION_REQUIRED', 'charges_enabled': False,
               'created_at': '2026-12-17T04:00:00+02:00'}
        directory, _ = self.directory([new, old])
        result = directory.payment_providers('company')
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]['status'], 'ACTION_REQUIRED')
        self.assertFalse(result[0]['charges_enabled'])
        self.assertEqual(result[0]['provider_code'], 'stripe')
        self.assertNotIn('provider_account_ref', result[0])
        result[0]['methods'][0]['code'] = 'changed'
        self.assertEqual(new['payment_methods'][0]['code'], 'card')

    def test_scope_and_capability_fail_before_data_read(self):
        directory, context = self.directory([])
        with self.assertRaises(PermissionError):
            directory.payment_providers('other')
        context.storage.query.assert_not_called()
        context.require.side_effect = PermissionError('denied')
        with self.assertRaises(PermissionError):
            directory.payment_providers('company')
        context.storage.query.assert_not_called()

    def test_rows_from_another_scope_are_excluded(self):
        directory, _ = self.directory([{**self.row(), 'empresa_id': 'other'}])
        self.assertEqual(directory.payment_providers('company'), [])

    def test_enable_returns_atomic_guards_for_connection_and_latest_index(self):
        row = self.row()
        directory, _ = self.directory([row])
        directory.storage.get.return_value = None
        guards = validate(directory.storage, {'paymentProviders': {
            'stripe': {'enabled': True, 'methods': {'card': True}}}})
        self.assertEqual(len(guards), 2)
        self.assertEqual(guards[0].table, 'runtime.provider_latest')
        self.assertIsNone(guards[0].before)
        self.assertEqual(guards[1].before, row)
        self.assertEqual(guards[1].after, row)

    def test_enable_rejects_disconnected_account_and_unavailable_methods(self):
        directory, _ = self.directory([{**self.row(), 'status': 'DISCONNECTED'}])
        with self.assertRaises(StorageConflict):
            validate(directory.storage, {'paymentProviders': {'stripe': {'enabled': True}}})
        directory, _ = self.directory([self.row()])
        with self.assertRaises(HttpError):
            validate(directory.storage, {'paymentProviders': {
                'stripe': {'enabled': True, 'methods': {'unverified_method': True}}}})

    def test_live_publication_cannot_enable_an_imported_test_account(self):
        directory, _ = self.directory([self.row()])
        with patch.dict('os.environ', {'NEXUS_STRIPE_MODE': 'live'}):
            self.assertEqual(directory.payment_providers('company'), [])
            with self.assertRaises(StorageConflict):
                validate(directory.storage, {'paymentProviders': {'stripe': {'enabled': True}}})

    def test_latest_index_mismatch_rejects_stale_publication(self):
        directory, _ = self.directory([self.row()])
        directory.storage.get.side_effect = [{'onboarding_id': 'newer-account'}, None]
        with self.assertRaises(StorageConflict):
            validate(directory.storage, {'paymentProviders': {'stripe': {'enabled': True}}})

    def test_disabled_stripe_is_allowed_without_a_connection(self):
        directory, _ = self.directory([])
        directory.storage.get.return_value = None
        self.assertEqual(len(validate(directory.storage,
            {'paymentProviders': {'stripe': {'enabled': False}}})), 1)

    def test_no_selected_methods_and_unsupported_provider_are_rejected(self):
        directory, _ = self.directory([self.row()])
        for providers in ({'stripe': {'enabled': True, 'methods': {'card': False}}},
                          {'paypal': {'enabled': True}}):
            with self.assertRaises(HttpError):
                validate(directory.storage, {'paymentProviders': providers})


if __name__ == '__main__':
    unittest.main()
