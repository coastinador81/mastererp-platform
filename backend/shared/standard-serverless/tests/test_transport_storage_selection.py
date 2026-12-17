"""Transport handlers must not execute a SQL repository for a Standard binding."""
from contextlib import ExitStack
import importlib
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch
from uuid import UUID, uuid4

from standard_serverless import StorageNotActive

BACKEND = next(p for p in Path(__file__).resolve().parents if p.name == 'backend')
CASES = [('2.10.1-drivers', 'drivers_api', 'DriversRepository', 'DynamoDriversRepository', 'drivers'),
         ('2.10.5-routes', 'routes_api', 'RoutesRepository', 'DynamoRoutesRepository', 'routes'),
         ('2.10.6-delivery-methods', 'delivery_methods_api', 'DeliveryMethodsRepository',
          'DynamoDeliveryMethodsRepository', 'delivery-methods')]


class TransportSelectionTests(TestCase):
    def test_standard_and_incomplete_binding_never_fall_back_to_sql(self):
        for module, package, sql_name, dynamo_name, suffix in CASES:
            sys.path.insert(0, str(BACKEND / 'modules/2.10-transport' / module))
            handler = importlib.import_module(package + '.handler')
            tenant, company, actor = [str(uuid4()) for _ in range(3)]
            event = {'headers': {'x-tenant-id': tenant}, 'pathParameters': {'company_id': company},
                'requestContext': {'http': {'method': 'GET', 'path': f'/v1/companies/{company}/{suffix}'},
                    'authorizer': {'jwt': {'claims': {'iss': 'issuer', 'sub': 'subject'}}}}}
            for available in (True, False):
                with self.subTest(module=module, available=available), ExitStack() as stack:
                    stack.enter_context(patch('tenant_security.db.db_connection'))
                    stack.enter_context(patch.object(handler, 'resolve_auth', return_value=SimpleNamespace(user_id=UUID(actor))))
                    legacy = stack.enter_context(patch.object(handler, sql_name))
                    modern = stack.enter_context(patch.object(handler, dynamo_name))
                    modern.return_value.list.return_value = {'items': []} if suffix == 'routes' else []
                    stack.enter_context(patch.object(handler, 'configured_sort_key', return_value=str.casefold, create=True))
                    resolver = stack.enter_context(patch.object(handler, 'operational_context'))
                    if available:
                        resolver.return_value = (Mock(), Mock())
                    else:
                        resolver.side_effect = StorageNotActive('Binding not active')
                    response = handler.lambda_handler(event, None)
                    self.assertEqual(response['statusCode'], 200 if available else 503)
                    legacy.assert_not_called()
                    if not available:
                        modern.assert_not_called()

    def test_missing_identity_does_not_open_sql_connection(self):
        for module, package, sql_name, dynamo_name, suffix in CASES:
            sys.path.insert(0, str(BACKEND / 'modules/2.10-transport' / module))
            handler = importlib.import_module(package + '.handler')
            with patch('tenant_security.db.db_connection') as connection:
                response = handler.lambda_handler({'headers': {}, 'requestContext': {'http': {'method': 'GET'}}}, None)
            self.assertEqual(response['statusCode'], 401)
            connection.assert_not_called()
