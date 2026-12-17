import copy
from decimal import Decimal
from types import SimpleNamespace
from unittest import TestCase
from uuid import uuid4

from standard_serverless import StorageConflict
from standard_serverless.admin import AdminContext
from routes_api.dynamo_repository import DynamoRoutesRepository
from tenant_security.http import HttpError


TENANT, COMPANY, NODE, ACTOR, DRIVER, ORDER, CUSTOMER = [str(uuid4()) for _ in range(7)]


class Memory:
    def __init__(self):
        self.scope = SimpleNamespace(tenant_id=TENANT, company_id=COMPANY)
        self.rows, self.commits, self.fail = {}, [], False

    def get(self, table, key):
        return next((copy.deepcopy(r) for r in self.rows.get(table, []) if all(r.get(k) == v for k, v in key.items())), None)

    def query(self, table):
        return copy.deepcopy(self.rows.get(table, []))

    def transact(self, mutations, token):
        if self.fail or any(self.get(m.table, m.key) != m.before for m in mutations):
            raise StorageConflict('Concurrent update')
        for m in mutations:
            self.rows[m.table] = [r for r in self.rows.get(m.table, []) if not all(r.get(k) == v for k, v in m.key.items())]
            if m.after is not None:
                self.rows[m.table].append(copy.deepcopy(m.after))
        self.commits.append(list(mutations))


class RouteTests(TestCase):
    def setUp(self):
        self.store, self.denied = Memory(), set()
        self.store.rows = {
            'operaciones.nodos': [{'id': NODE}],
            'operaciones.pedidos': [{'id': ORDER, 'estado': 'READY', 'ruta_ref': None, 'version': 1,
                'numero': 'ORD-TEST', 'cliente_id': CUSTOMER, 'cliente_snapshot': {'name': 'Cliente'},
                'entrega_snapshot': {'latitude': Decimal('38.7'), 'longitude': Decimal('-9.1')}}],
            'transporte.repartidores': [{'id': DRIVER, 'usuario_id': ACTOR, 'estado': 'ACTIVE',
                'disponibilidad': 'AVAILABLE', 'acceso_estado': 'LINKED', 'version': 1}],
            'transporte.repartidor_nodos': [{'repartidor_id': DRIVER, 'nodo_id': NODE, 'activo': True}]}

    def repo(self, actor=ACTOR):
        return DynamoRoutesRepository(AdminContext(self.store, actor, str(uuid4()),
            lambda a, t, c, cap, permission, node: permission not in self.denied))

    def planned(self):
        return self.repo().create(COMPANY, {'node_id': NODE, 'date': '2026-12-17', 'order_ids': [ORDER]}, 'route-create')

    def started(self):
        route = self.planned()
        self.repo().assign(COMPANY, route['id'], {'version': 1, 'driver_id': DRIVER})
        self.repo().start_driver_route(COMPANY)
        return route['id']

    def test_failed_attempt_closes_route_without_restoring_stock_or_rerouting(self):
        identifier = self.started()
        result = self.repo().deliver(COMPANY, identifier, ORDER, {'status': 'FAILED', 'evidence': {'reason': 'Ausente'}})
        self.assertTrue(result['route_completed'])
        self.assertEqual(self.store.rows['operaciones.pedidos'][0]['estado'], 'READY')
        self.assertIsNone(self.store.rows['operaciones.pedidos'][0]['ruta_ref'])
        self.assertEqual(self.store.rows['transporte.repartidores'][0]['disponibilidad'], 'AVAILABLE')
        self.assertNotIn('catalogo.inventarios', self.store.rows)
        self.assertTrue(self.repo().deliver(COMPANY, identifier, ORDER,
            {'status': 'FAILED', 'evidence': {'reason': 'Repeated'}})['idempotent'])
        with self.assertRaises(StorageConflict):
            self.repo().create(COMPANY, {'node_id': NODE, 'date': '2026-12-18', 'order_ids': [ORDER]}, 'cannot-reroute')

    def test_delivery_requires_own_linked_driver_and_precise_nearby_gps(self):
        identifier = self.started()
        with self.assertRaises(PermissionError):
            self.repo(str(uuid4())).deliver(COMPANY, identifier, ORDER, {'status': 'DELIVERED', 'evidence': {}})
        for evidence in ({}, {'latitude': 0, 'longitude': 0, 'accuracy_meters': 5},
                         {'latitude': True, 'longitude': 0, 'accuracy_meters': 5}):
            with self.assertRaises(HttpError):
                self.repo().deliver(COMPANY, identifier, ORDER, {'status': 'DELIVERED', 'evidence': evidence})
        result = self.repo().deliver(COMPANY, identifier, ORDER, {'status': 'DELIVERED',
            'evidence': {'latitude': Decimal('38.7'), 'longitude': Decimal('-9.1'), 'accuracy_meters': 5}})
        self.assertEqual(result['route']['stops'][0]['evidence']['method'], 'DRIVER_GPS')
        self.assertEqual(self.store.rows['operaciones.pedidos'][0]['estado'], 'DELIVERED')

    def test_create_replay_stale_assign_scope_and_atomic_failure(self):
        route = self.planned()
        self.assertEqual(self.planned(), route)
        with self.assertRaises(StorageConflict):
            self.repo().assign(COMPANY, route['id'], {'version': 0, 'driver_id': DRIVER})
        with self.assertRaises(PermissionError):
            self.repo().get(str(uuid4()), route['id'])
        self.denied.add('operations.routes.write')
        with self.assertRaises(PermissionError):
            self.repo().assign(COMPANY, route['id'], {'version': 1, 'driver_id': DRIVER})
        self.denied.clear()
        before = copy.deepcopy(self.store.rows)
        self.store.fail = True
        with self.assertRaises(StorageConflict):
            self.repo().assign(COMPANY, route['id'], {'version': 1, 'driver_id': DRIVER})
        self.assertEqual(self.store.rows, before)

    def test_archive_releases_pending_orders_and_directory_omits_archive(self):
        identifier = self.started()
        current = self.store.get('operaciones.rutas', {'id': identifier})
        result = self.repo().archive(COMPANY, identifier, {'version': current['version'], 'reason': 'Cancelada por lluvia'})
        self.assertEqual(result['status'], 'CANCELLED')
        self.assertEqual(self.store.rows['operaciones.pedidos'][0]['estado'], 'READY')
        self.assertEqual(self.repo().list(COMPANY, None, None, 50, 0)['total'], 0)
