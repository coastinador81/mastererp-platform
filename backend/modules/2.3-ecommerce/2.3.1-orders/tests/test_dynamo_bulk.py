from copy import deepcopy
from unittest import TestCase
from uuid import uuid4
from standard_serverless import StorageConflict
from tenant_security.http import HttpError
from orders_api.dynamo_repository import DynamoOrdersRepository
import test_dynamo_read as fixtures


class BulkTests(TestCase):
    def setUp(self):
        fixture = fixtures.OrderReadTests()
        fixture.setUp()
        self.store = fixture.store
        self.repository = DynamoOrdersRepository(fixture.context, fixture.repo.identity_names, fixture.repo.finance_subscription)
        first = self.store.rows['operaciones.pedidos'][0]
        first['pago_snapshot'] = {'method': 'cash', 'status': 'PENDING_COLLECTION'}
        second = str(uuid4())
        self.store.rows['operaciones.pedidos'].append({**deepcopy(first), 'id': second, 'numero': 'ORD-SECOND'})
        self.orders = [{'id': fixtures.ORDER, 'version': 1}, {'id': second, 'version': 1}]
        self.payload = {'status': 'CONFIRMED', 'reason': 'MANUAL_OPERATION', 'detail': None}

    def test_multiple_confirmations_have_one_commit_and_preserve_pending_collection(self):
        results = self.repository.bulk_transition(fixtures.COMPANY, self.orders, self.payload)
        self.assertEqual([row['status'] for row in results], ['CONFIRMED', 'CONFIRMED'])
        self.assertTrue(all(row['payment_snapshot']['status'] == 'PENDING_COLLECTION' for row in results))
        self.assertEqual(len(self.store.commits), 1)
        self.assertEqual(len(self.store.rows['operaciones.pedido_eventos']), 3)

    def test_later_stale_order_rolls_back_earlier_planned_confirmation(self):
        self.orders[1]['version'] = 2
        before = deepcopy(self.store.rows)
        with self.assertRaises(StorageConflict):
            self.repository.bulk_transition(fixtures.COMPANY, self.orders, self.payload)
        self.assertEqual(self.store.rows, before)
        self.assertFalse(self.store.commits)

    def test_final_storage_conflict_leaves_every_order_pending(self):
        before = deepcopy(self.store.rows)
        self.store.fail = True
        with self.assertRaises(StorageConflict):
            self.repository.bulk_transition(fixtures.COMPANY, self.orders, self.payload)
        self.assertEqual(self.store.rows, before)

    def test_duplicate_order_is_rejected_before_any_changes(self):
        with self.assertRaises(HttpError):
            self.repository.bulk_transition(fixtures.COMPANY, [self.orders[0]] * 2, self.payload)
        self.assertFalse(self.store.commits)
