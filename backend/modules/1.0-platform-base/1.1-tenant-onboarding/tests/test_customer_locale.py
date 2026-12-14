import json
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch
from uuid import uuid4
from tenant_security.http import HttpError
from tenant_onboarding.services.tenants import create_tenant
from tenant_onboarding.services import customer_creation as customers


class CustomerLocaleTests(unittest.TestCase):
    def test_tenant_language_initialization_cannot_reset_a_replayed_tenant(self):
        tenant = uuid4()
        connection = Mock()
        def execute(sql, parameters):
            return SimpleNamespace(fetchone=lambda: {'tenant_id': tenant} if 'create_tenant_with_owner' in sql
                else {'id': tenant, 'default_locale': 'pt-PT'} if 'SELECT id,' in sql else None)
        connection.execute.side_effect = execute
        auth = SimpleNamespace(user_id=uuid4(), claims={}, can_create_tenant=lambda: True)
        create_tenant(connection, auth, {'code': 'shop', 'slug': 'shop', 'name': 'Shop',
            'locale': 'pt-PT', 'country_code': 'PT', 'timezone': 'Europe/Lisbon'})
        update = next(call for call in connection.execute.call_args_list if 'UPDATE plataforma.tenants' in call.args[0])
        self.assertIn('created_at=transaction_timestamp()', update.args[0])
        self.assertIn("default_locale='es'", update.args[0])
        self.assertEqual(update.args[1], ('pt-PT', 'PT', 'Europe/Lisbon', tenant))

    def test_invalid_locale_is_rejected_before_creating_a_tenant(self):
        connection = Mock()
        auth = SimpleNamespace(user_id=uuid4(), claims={}, can_create_tenant=lambda: True)
        with self.assertRaises(HttpError):
            create_tenant(connection, auth, {'code': 'shop', 'slug': 'shop', 'name': 'Shop', 'locale': 'portuguese'})
        connection.execute.assert_not_called()

    def test_new_store_inherits_language_without_changing_currency(self):
        connection = Mock()
        node = {'id': str(uuid4()), 'code': 'MAIN', 'status': 'ACTIVE', 'accepts_orders': True}
        store = {'id': str(uuid4()), 'status': 'ACTIVE', 'domain': 'shop.example.test'}
        def execute(sql, parameters=None):
            value = [node] if 'nodos_leer' in sql else [] if 'tiendas_leer' in sql else store
            return SimpleNamespace(fetchone=lambda: {'value': value})
        connection.execute.side_effect = execute
        customers._ensure_storefront(connection, uuid4(), 'Shop', 'PT', 'USD', store['domain'], 'fixture', 'pt-PT')
        create = next(call for call in connection.execute.call_args_list if 'tienda_configurar' in call.args[0])
        configuration = json.loads(create.args[1][-1])['configuration']
        self.assertEqual(configuration, {'currency': 'USD',
            'localization': {'baseLocale': 'pt-PT', 'enabledLocales': ['pt-PT']}})

    def test_existing_active_store_retains_its_language_and_translations_on_replay(self):
        connection = Mock()
        node = {'id': str(uuid4()), 'code': 'MAIN', 'status': 'ACTIVE', 'accepts_orders': True}
        store = {'id': str(uuid4()), 'status': 'ACTIVE', 'domain': 'shop.example.test',
                 'configuration': {'localization': {'baseLocale': 'es-ES'}}}
        connection.execute.side_effect = lambda sql, parameters=None: SimpleNamespace(
            fetchone=lambda: {'value': [node] if 'nodos_leer' in sql else [store]})
        customers._ensure_storefront(connection, uuid4(), 'Shop', 'PT', 'EUR', store['domain'], 'fixture', 'pt-PT')
        self.assertFalse(any('tienda_configurar' in call.args[0] for call in connection.execute.call_args_list))

    def test_customer_creation_forwards_the_selected_locale_to_tenant_and_store(self):
        tenant, company, installation = uuid4(), uuid4(), uuid4()
        connection = Mock()
        connection.execute.return_value.fetchone.side_effect = [{'id': company}, {'amount': 2}]
        body = {'customer_ref': 'acc_123456789abc', 'company_name': 'Shop', 'country_code': 'PT',
                'base_currency_code': 'EUR', 'timezone': 'Europe/Lisbon', 'locale': 'pt-PT',
                'storefront_domain': 'shop.example.test', 'modules': ['digital_sales.ecommerce'],
                'idempotency_key': 'fixture-create-shop'}
        with patch.object(customers.tenants, 'create_tenant', return_value={'tenant': {'id': tenant}}) as create, \
                patch.object(customers.deployments, 'create_installation', return_value={'installation': {'id': installation}}), \
                patch.object(customers, 'provision_tenant', return_value={}), \
                patch.object(customers, '_ensure_storefront', return_value={}) as storefront:
            customers.create_customer(connection, Mock(), uuid4(), body)
        self.assertEqual(create.call_args.args[2]['locale'], 'pt-PT')
        self.assertEqual(storefront.call_args.args[-1], 'pt-PT')
