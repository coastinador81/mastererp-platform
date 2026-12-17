from contextlib import contextmanager
from unittest import TestCase
from unittest.mock import Mock, patch
from uuid import uuid4
from types import SimpleNamespace

from standard_serverless import StorageNotActive, StorageConflict
from orders_api import handler
from orders_api.storage import repository_for
from orders_api.dynamo_repository import DynamoOrdersRepository
import test_dynamo_read as read_fixtures
from test_dynamo_read import COMPANY, ORDER


class OrdersStorageTests(TestCase):
    def setUp(self):
        self.connection = Mock()
        self.actor, self.tenant, self.company, self.correlation = [str(uuid4()) for _ in range(4)]

    def test_no_standard_target_preserves_existing_repository(self):
        with patch('orders_api.storage.resolve_target', return_value=None):
            repository, standard = repository_for(self.connection, self.actor, self.tenant, self.company, self.correlation)
        self.assertFalse(standard)
        self.assertIs(repository.connection, self.connection)

    def test_invalid_standard_binding_never_constructs_sql_repository(self):
        with patch('orders_api.storage.resolve_target', side_effect=StorageNotActive('frozen')), \
             patch('orders_api.storage.OrdersRepository') as sql:
            with self.assertRaises(StorageNotActive):
                repository_for(self.connection, self.actor, self.tenant, self.company, self.correlation)
            sql.assert_not_called()

    def event(self):
        return {'headers': {'X-Tenant-Id': self.tenant}, 'pathParameters': {'company_id': self.company, 'order_id': ORDER},
                'requestContext': {'http': {'method': 'GET', 'path': '/v1/companies/x/orders/y'},
                                   'authorizer': {'jwt': {'claims': {'iss': 'https://issuer', 'sub': 'subject'}}}}}

    def test_http_handler_renders_conflicts_and_inactive_storage_without_sql_fallback(self):
        @contextmanager
        def transaction(**kwargs):
            yield self.connection
        for error, status in [(StorageNotActive('frozen'), 503), (StorageConflict('changed'), 409), (PermissionError(), 403)]:
            with self.subTest(status=status), patch.dict('sys.modules', {'tenant_security.db': SimpleNamespace(db_connection=transaction)}), \
                 patch.object(handler, 'resolve_auth', return_value=Mock(user_id=self.actor)), \
                 patch('orders_api.storage.repository_for', side_effect=error), patch.object(handler, 'OrdersRepository') as sql:
                self.assertEqual(handler.lambda_handler(self.event(), None)['statusCode'], status)
                sql.assert_not_called()

    def test_http_handler_uses_selected_dynamo_repository_and_exact_numeric_response(self):
        from decimal import Decimal
        @contextmanager
        def transaction(**kwargs):
            yield self.connection
        repository = Mock()
        repository.get.return_value = {'total': Decimal('1.234567890123456789')}
        with patch.dict('sys.modules', {'tenant_security.db': SimpleNamespace(db_connection=transaction)}), \
             patch.object(handler, 'resolve_auth', return_value=Mock(user_id=self.actor)), \
             patch('orders_api.storage.repository_for', return_value=(repository, True)):
            response = handler.lambda_handler(self.event(), None)
        self.assertEqual(response['statusCode'], 200)
        self.assertIn('1.234567890123456789', response['body'])
        repository.get.assert_called_once_with(self.company, ORDER)

    def test_unsupported_commands_are_explicit_and_do_not_reach_sql(self):
        setup = read_fixtures.OrderReadTests()
        setup.setUp()
        repository = DynamoOrdersRepository(setup.context, setup.repo.identity_names, setup.repo.finance_subscription)
        from tenant_security.http import HttpError
        for method in [repository.create]:
            with self.assertRaises(HttpError) as error: method(COMPANY, ORDER, {})
            self.assertEqual(error.exception.status, 503)
        self.assertEqual(repository.get(COMPANY, ORDER)['id'], ORDER)
