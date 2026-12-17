from copy import deepcopy
from decimal import Decimal
from unittest import TestCase
from unittest.mock import Mock
from uuid import uuid4

from standard_serverless import StorageConflict
from tenant_security.http import HttpError
from orders_api.dynamo_repository import DynamoOrdersRepository
import test_dynamo_read as fixtures


class AddressCorrectionTests(TestCase):
    def setUp(self):
        fixture = fixtures.OrderReadTests()
        fixture.setUp()
        self.fixture, self.store = fixture, fixture.store
        self.repository = DynamoOrdersRepository(fixture.context, fixture.repo.identity_names, fixture.repo.finance_subscription)
        self.payload = {'version': 1, 'address': 'Rua do Comercio 12', 'latitude': 38.72,
                        'longitude': -9.14, 'reason': 'Customer supplied the correct address'}

    def test_correction_preserves_snapshot_payment_stock_and_atomic_trace(self):
        current = self.store.rows['operaciones.pedidos'][0]
        current['entrega_snapshot'] = {'phone': '+351912345678', 'kind': 'DELIVERY'}
        before = deepcopy(self.store.rows)
        result = self.repository.correct_address(fixtures.COMPANY, fixtures.ORDER, self.payload)
        self.assertEqual(result['version'], 2)
        self.assertEqual(result['delivery_snapshot']['phone'], '+351912345678')
        self.assertEqual(result['delivery_snapshot']['latitude'], Decimal('38.72'))
        self.assertEqual(result['history'][-1]['reason'], 'DELIVERY_ADDRESS_CORRECTED')
        self.assertEqual(result['payment_snapshot'], before['operaciones.pedidos'][0]['pago_snapshot'])
        self.assertEqual(len(self.store.commits), 1)
        self.assertEqual({m.table for m in self.store.commits[0]},
                         {'operaciones.pedidos', 'operaciones.pedido_eventos', 'auditoria.events'})

    def test_stale_version_assigned_route_or_terminal_order_cannot_change_address(self):
        current = self.store.rows['operaciones.pedidos'][0]
        original = deepcopy(current)
        route = str(uuid4())
        for changes in [{'version': 2}, {'estado': 'DELIVERED'}, {'ruta_ref': route}]:
            current.clear(); current.update(original, **changes)
            with self.assertRaises(StorageConflict):
                self.repository.correct_address(fixtures.COMPANY, fixtures.ORDER, self.payload)
        current.clear(); current.update(original)
        self.store.rows['operaciones.rutas'] = [{'id': route, 'estado': 'ASSIGNED'}]
        self.store.rows['operaciones.ruta_paradas'] = [{'ruta_id': route, 'pedido_id': fixtures.ORDER, 'estado': 'PENDING'}]
        with self.assertRaises(StorageConflict):
            self.repository.correct_address(fixtures.COMPANY, fixtures.ORDER, self.payload)
        self.assertFalse(self.store.commits)

    def test_coordinates_permissions_and_transaction_failure_leave_no_changes(self):
        before = deepcopy(self.store.rows)
        for coordinates in [{'latitude': True}, {'latitude': float('nan')}, {'longitude': 181}, {'latitude': None}]:
            with self.assertRaises(HttpError):
                self.repository.correct_address(fixtures.COMPANY, fixtures.ORDER, {**self.payload, **coordinates})
        self.fixture.denied.add(('operations.orders.address.correct', fixtures.BRANCH))
        with self.assertRaises(PermissionError):
            self.repository.correct_address(fixtures.COMPANY, fixtures.ORDER, self.payload)
        self.fixture.denied.clear()
        self.store.fail = True
        with self.assertRaises(StorageConflict):
            self.repository.correct_address(fixtures.COMPANY, fixtures.ORDER, self.payload)
        self.assertEqual(self.store.rows, before)
