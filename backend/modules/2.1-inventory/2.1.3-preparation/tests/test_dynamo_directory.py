from unittest import TestCase
from uuid import uuid4
from standard_serverless.admin import AdminContext
from preparation_api.dynamo_repository import DynamoPreparationRepository
from tenant_security.http import HttpError
from test_dynamo_preparation import Memory, TENANT, COMPANY, ACTOR, NODE, ORDER


class PreparationDirectoryTests(TestCase):
    def setUp(self):
        self.storage = Memory()
        self.denied = set()
        self.context = AdminContext(self.storage, ACTOR, str(uuid4()),
                                    lambda actor, tenant, company, capability, permission, node: node not in self.denied)
        self.repository = DynamoPreparationRepository(self.context)
        self.storage.rows['operaciones.pedidos'][0].update(numero='ORD-FIRST', cliente_snapshot={'name': 'Customer'})
        self.repository.start(COMPANY, ORDER, {'node_id': NODE, 'order_version': 1})

    def test_directory_filters_before_pagination_and_keeps_stable_timestamp_order(self):
        base = self.storage.rows['operaciones.preparaciones'][0]
        order = self.storage.rows['operaciones.pedidos'][0]
        second = str(uuid4())
        self.storage.rows['operaciones.pedidos'].append({**order, 'id': second, 'numero': 'ORD-SECOND'})
        self.storage.rows['operaciones.preparaciones'].append({**base, 'pedido_id': second, 'estado': 'COMPLETED'})
        first = self.repository.list(COMPANY, query='customer', limit=1)
        next_page = self.repository.list(COMPANY, query='customer', limit=1, offset=first['next_offset'])
        self.assertEqual(first['total'], 2)
        self.assertEqual([first['items'][0]['order_id'], next_page['items'][0]['order_id']], sorted([ORDER, second]))
        self.assertIsNone(next_page['next_offset'])
        filtered = self.repository.list(COMPANY, status='COMPLETED', query='SECOND')
        self.assertEqual([row['order_id'] for row in filtered['items']], [second])

    def test_node_denials_apply_to_direct_access_counts_and_pages(self):
        self.denied.add(NODE)
        self.assertEqual(self.repository.list(COMPANY), {'items': [], 'total': 0, 'next_offset': None})
        with self.assertRaises(PermissionError): self.repository.get(COMPANY, ORDER)
        for arguments in [{'limit': 0}, {'offset': -1}, {'query': 'x' * 121}]:
            with self.assertRaises(HttpError): self.repository.list(COMPANY, **arguments)
