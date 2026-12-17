import json
from contextlib import nullcontext
from decimal import Decimal
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch
from uuid import uuid4

from ecommerce_api.handler import lambda_handler
from standard_serverless.store import StorageNotActive


class PublicRoutingTests(TestCase):
    def setUp(self):
        self.node = str(uuid4())
        self.tenant = str(uuid4())
        self.connection = Mock()
        self.event = {'headers': {'X-Tenant-Id': self.tenant}, 'queryStringParameters': {
            'domain': 'salascorreia.pt', 'node_id': self.node}}
        self.projection = Mock()

    def invoke(self, route, method='GET', payload=None):
        event = {**self.event, 'requestContext': {'http': {'path': '/v1/storefront/' + route, 'method': method}}}
        if payload is not None:
            event['body'] = payload
        db = SimpleNamespace(db_connection=lambda **kwargs: nullcontext(self.connection))
        with patch.dict('sys.modules', {'tenant_security.db': db}), \
             patch('ecommerce_api.handler.public_repository', return_value=self.projection) as select, \
             patch('ecommerce_api.handler.EcommerceRepository') as legacy:
            response = lambda_handler(event, None)
            select.assert_called_once_with(self.connection, self.tenant, 'salascorreia.pt')
            legacy.assert_not_called()
            return response

    def test_all_public_routes_use_selected_projection(self):
        self.projection.public_catalog.return_value = {'products': []}
        self.assertEqual(self.invoke('catalog')['statusCode'], 200)
        self.projection.public_catalog.assert_called_once_with('salascorreia.pt', 100, self.node)
        self.projection.public_delivery_methods.return_value = []
        self.assertEqual(self.invoke('delivery-methods')['statusCode'], 200)
        self.projection.public_delivery_methods.assert_called_once_with('salascorreia.pt', self.node)
        payload = json.dumps({'domain': 'salascorreia.pt', 'node_id': self.node,
                              'method_id': self.node, 'delivery': {}})[:-1] + ', "subtotal":123456789012.123456}'
        self.projection.delivery_quote.return_value = {'method_type':'DELIVERY','rule':{'kind':'FIXED'},
                                                       'fee': Decimal('1.12')}
        self.assertEqual(self.invoke('delivery-quotes', 'POST', payload)['statusCode'], 200)
        self.projection.delivery_quote.assert_called_once_with('salascorreia.pt', self.node, self.node,
                                                               Decimal('123456789012.123456'), {})

    def test_frozen_projection_returns_service_unavailable(self):
        self.projection.public_catalog.side_effect = StorageNotActive('runtime frozen')
        self.assertEqual(self.invoke('catalog')['statusCode'], 503)
