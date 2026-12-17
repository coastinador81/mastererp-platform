"""Inventory HTTP numeric conformance with real, isolated DynamoDB storage."""
from contextlib import contextmanager
from decimal import Decimal
import json
from types import SimpleNamespace
from unittest import TestCase, skipUnless
from unittest.mock import Mock, patch
from uuid import uuid4

from standard_serverless import Mutation
from standard_serverless.admin import AdminContext
from inventory_api.handler import lambda_handler
import test_dynamo_preparation_local as local
from test_dynamo_preparation import TENANT, COMPANY, ACTOR, NODE


@skipUnless(local.ENDPOINT, 'Requires isolated DynamoDB Local')
class InventoryHttpLocalTests(TestCase):
    def setUp(self):
        local.DynamoLocalPreparationTests.setUp(self)

    def test_fractional_stock_survives_http_and_dynamo_without_float_rounding(self):
        stock = self.store.query('catalogo.inventarios')[0]
        product = stock['producto_id']
        key = {name: stock[name] for name in ('tenant_id', 'empresa_id', 'nodo_id', 'producto_id')}
        self.store.transact([Mutation('catalogo.productos', {'id': product}, None,
            {'id': product, 'codigo': 'P-EXACT', 'nombre': 'Exact product'}),
            Mutation('catalogo.inventarios', key, stock, {**stock, 'ventas_habilitadas': True})], uuid4().hex)
        connection = Mock()
        @contextmanager
        def transaction(**kwargs): yield connection
        event = {'headers': {'X-Tenant-Id': TENANT, 'Idempotency-Key': 'stock-exact'},
            'body': '{"stock":123456789012.123456,"version":2,"reason":"Verified stock count"}',
            'pathParameters': {'company_id': COMPANY, 'node_id': NODE, 'product_id': product},
            'requestContext': {'http': {'method': 'PUT', 'path': '/v1/inventory/product/stock'},
                'authorizer': {'jwt': {'claims': {'iss': 'https://issuer.test', 'sub': 'verified-subject'}}}}}
        context = AdminContext(self.store, ACTOR, str(uuid4()), lambda *args: True)
        with patch.dict('sys.modules', {'tenant_security.db': SimpleNamespace(db_connection=transaction)}), \
             patch('inventory_api.handler.resolve_auth', return_value=SimpleNamespace(user_id=ACTOR)), \
             patch('inventory_api.storage.operational_context', return_value=(context, None)), \
             patch('inventory_api.storage.configured_sort_key', return_value=lambda name: name), \
             patch('inventory_api.storage.InventoryRepository') as sql:
            response = lambda_handler(event, None)
            self.assertEqual(response['statusCode'], 200)
            value = json.loads(response['body'], parse_float=Decimal)
            self.assertEqual(value['stock'], Decimal('123456789012.123456'))
            self.assertEqual(self.store.get('catalogo.inventarios', key)['existencia'], value['stock'])
            sql.assert_not_called()
