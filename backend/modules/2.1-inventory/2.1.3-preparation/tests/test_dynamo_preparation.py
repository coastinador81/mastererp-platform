import copy
from decimal import Decimal
from types import SimpleNamespace
from unittest import TestCase
from uuid import uuid4

from standard_serverless import StorageConflict
from standard_serverless.admin import AdminContext
from preparation_api.dynamo_repository import DynamoPreparationRepository


TENANT, COMPANY, ACTOR, NODE, PRODUCT, ORDER, LINE, RESERVATION = [str(uuid4()) for _ in range(8)]
SCOPE = {'tenant_id': TENANT, 'empresa_id': COMPANY}


class Memory:
    scope = SimpleNamespace(tenant_id=TENANT, company_id=COMPANY)

    def __init__(self):
        self.commits, self.fail = [], False
        self.rows = {
            'operaciones.pedidos': [{**SCOPE, 'id': ORDER, 'sucursal_id': NODE, 'estado': 'CONFIRMED',
                                    'version': 1, 'reserva_inventario_ref': RESERVATION,
                                    'pago_snapshot': {'method': 'cash', 'status': 'PENDING_COLLECTION'},
                                    'metodo_entrega_snapshot': {'type': 'PICKUP'}, 'entrega_snapshot': {}}],
            'operaciones.pedido_lineas': [{**SCOPE, 'id': LINE, 'pedido_id': ORDER, 'posicion': 1,
                                          'producto_id': PRODUCT, 'cantidad': Decimal('1.25')}],
            'catalogo.reservas_inventario': [{**SCOPE, 'id': RESERVATION, 'estado': 'ACTIVE', 'nodo_id': NODE}],
            'catalogo.reserva_inventario_lineas': [{**SCOPE, 'reserva_id': RESERVATION,
                                                  'nodo_id': NODE, 'producto_id': PRODUCT, 'cantidad': Decimal('1.25')}],
            'operaciones.nodos': [{**SCOPE, 'id': NODE, 'estado': 'ACTIVE'}],
            'catalogo.inventarios': [{**SCOPE, 'nodo_id': NODE, 'producto_id': PRODUCT, 'version': 2,
                                     'existencia': Decimal('10'), 'reservado': Decimal('1.25'),
                                     'disponible': Decimal('8.75')}]}

    def get(self, table, key):
        return next((copy.deepcopy(row) for row in self.rows.get(table, [])
                     if all(row.get(k) == v for k, v in key.items())), None)

    def query(self, table):
        return copy.deepcopy(self.rows.get(table, []))

    def transact(self, changes, token):
        if self.fail:
            raise StorageConflict('Injected transaction conflict')
        keys = [(m.table, tuple(sorted(m.key.items()))) for m in changes]
        if len(set(keys)) != len(keys):
            raise AssertionError('Duplicate transaction target')
        for change in changes:
            if self.get(change.table, change.key) != change.before:
                raise StorageConflict('Concurrent change')
        for change in changes:
            rows = self.rows.setdefault(change.table, [])
            rows[:] = [row for row in rows if not all(row.get(k) == v for k, v in change.key.items())]
            if change.after is not None:
                rows.append(copy.deepcopy(change.after))
        self.commits.append(changes)


class PreparationTests(TestCase):
    def setUp(self):
        self.store, self.allowed = Memory(), True
        self.repo = DynamoPreparationRepository(AdminContext(self.store, ACTOR, str(uuid4()), lambda *args: self.allowed))

    def started(self):
        return self.repo.start(COMPANY, ORDER, {'node_id': NODE, 'order_version': 1})

    def ready_to_complete(self):
        self.started()
        return self.repo.item(COMPANY, ORDER, LINE, {'version': 1, 'status': 'DONE'})

    def test_complete_updates_order_reservation_stock_event_and_audit_atomically(self):
        prep = self.ready_to_complete()
        result = self.repo.complete(COMPANY, ORDER, {'version': prep['version']})
        self.assertEqual(result['status'], 'COMPLETED')
        self.assertEqual(self.store.get('operaciones.pedidos', {'id': ORDER})['estado'], 'READY')
        self.assertEqual(self.store.get('catalogo.reservas_inventario', {'id': RESERVATION})['estado'], 'COMMITTED')
        stock = self.store.rows['catalogo.inventarios'][0]
        self.assertEqual((stock['existencia'], stock['reservado'], stock['disponible']), (Decimal('8.75'), 0, Decimal('8.75')))
        tables = {change.table for change in self.store.commits[-1]}
        self.assertTrue({'auditoria.events', 'operaciones.pedido_eventos', 'catalogo.movimientos_inventario'} <= tables)
        before = copy.deepcopy(self.store.rows)
        with self.assertRaises(StorageConflict):
            self.repo.complete(COMPANY, ORDER, {'version': result['version']})
        self.assertEqual(before, self.store.rows)

    def test_pending_lines_stale_versions_and_wrong_node_never_consume_stock(self):
        with self.assertRaises(StorageConflict):
            self.repo.start(COMPANY, ORDER, {'node_id': str(uuid4()), 'order_version': 1})
        self.started()
        with self.assertRaises(StorageConflict):
            self.repo.complete(COMPANY, ORDER, {'version': 1})
        self.repo.item(COMPANY, ORDER, LINE, {'version': 1, 'status': 'DONE'})
        with self.assertRaises(StorageConflict):
            self.repo.complete(COMPANY, ORDER, {'version': 1})
        self.assertEqual(self.store.rows['catalogo.inventarios'][0]['existencia'], 10)

    def test_transaction_conflict_keeps_every_entity_unchanged(self):
        prep = self.ready_to_complete()
        before = copy.deepcopy(self.store.rows)
        self.store.fail = True
        with self.assertRaises(StorageConflict):
            self.repo.complete(COMPANY, ORDER, {'version': prep['version']})
        self.assertEqual(before, self.store.rows)

    def test_permissions_and_company_binding_are_enforced(self):
        self.allowed = False
        with self.assertRaises(PermissionError):
            self.started()
        self.allowed = True
        with self.assertRaises(PermissionError):
            self.repo.start(ACTOR, ORDER, {'node_id': NODE, 'order_version': 1})
        self.assertFalse(self.store.commits)

    def test_orphan_preparing_creates_checklist_without_second_transition(self):
        self.store.rows['operaciones.pedidos'][0]['estado'] = 'PREPARING'
        self.started()
        self.assertEqual(self.store.rows['operaciones.pedidos'][0]['version'], 1)
        self.assertFalse(self.store.rows.get('operaciones.pedido_eventos'))

    def test_reservation_mismatch_cannot_consume_another_quantity(self):
        prep = self.ready_to_complete()
        self.store.rows['catalogo.reserva_inventario_lineas'][0]['cantidad'] = Decimal('2')
        with self.assertRaises(StorageConflict):
            self.repo.complete(COMPANY, ORDER, {'version': prep['version']})
        self.assertEqual(self.store.rows['catalogo.inventarios'][0]['existencia'], 10)
