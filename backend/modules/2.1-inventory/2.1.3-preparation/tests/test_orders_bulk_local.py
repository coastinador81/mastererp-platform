"""Bulk order commands commit atomically in real, isolated DynamoDB Local."""
from decimal import Decimal
from unittest import TestCase, skipUnless
from uuid import uuid4
from standard_serverless import Mutation, StorageConflict
from standard_serverless.admin import AdminContext
from orders_api.dynamo_repository import DynamoOrdersRepository
import test_dynamo_preparation_local as local
from test_dynamo_preparation import TENANT, COMPANY, ACTOR, ORDER, LINE


@skipUnless(local.ENDPOINT, 'Requires isolated DynamoDB Local')
class OrdersBulkLocalTests(TestCase):
    def setUp(self):
        local.DynamoLocalPreparationTests.setUp(self)
        self.second = str(uuid4())
        before = self.store.get('operaciones.pedidos', {'id': ORDER})
        first = {**before, 'estado': 'PENDING', 'numero': 'ORD-FIRST', 'cliente_snapshot': {'name': 'Customer'},
            'cliente_id': str(uuid4()), 'moneda': 'EUR', 'subtotal': Decimal('1.25'), 'total': Decimal('1.25'),
            'tarifa_entrega': Decimal(0), 'creado_en': '2026-12-16T10:00:00Z'}
        line = self.store.get('operaciones.pedido_lineas', {'id': LINE})
        enriched = {**line, 'producto_nombre': 'Product', 'precio_unitario': Decimal(1), 'subtotal': Decimal('1.25')}
        self.store.transact([Mutation('operaciones.pedidos', {'id': ORDER}, before, first),
            Mutation('operaciones.pedidos', {'id': self.second}, None, {**first, 'id': self.second, 'numero': 'ORD-SECOND'}),
            Mutation('operaciones.pedido_lineas', {'id': LINE}, line, enriched)], uuid4().hex)
        context = AdminContext(self.store, ACTOR, str(uuid4()), lambda *args: True)
        self.repository = DynamoOrdersRepository(context, lambda tenant, ids: {key: None for key in ids}, lambda *args: False)
        self.payload = {'status': 'CONFIRMED', 'reason': 'MANUAL_OPERATION', 'detail': None}

    def test_bulk_confirmation_commits_together_and_stale_member_does_not_partially_confirm(self):
        orders = [{'id': ORDER, 'version': 1}, {'id': self.second, 'version': 2}]
        with self.assertRaises(StorageConflict):
            self.repository.bulk_transition(COMPANY, orders, self.payload)
        self.assertTrue(all(row['estado'] == 'PENDING' for row in self.store.query('operaciones.pedidos')))
        self.assertEqual(self.store.query('operaciones.pedido_eventos'), [])
        orders[1]['version'] = 1
        response = self.repository.bulk_transition(COMPANY, orders, self.payload)
        self.assertEqual([row['status'] for row in response], ['CONFIRMED', 'CONFIRMED'])
        self.assertEqual(len(self.store.query('operaciones.pedido_eventos')), 2)
        self.assertEqual(len(self.store.query('plataforma.idempotency_keys')), 2)
