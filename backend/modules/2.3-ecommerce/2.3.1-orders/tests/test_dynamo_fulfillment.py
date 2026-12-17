import copy
from decimal import Decimal
from uuid import uuid4
from unittest import TestCase

from standard_serverless import StorageConflict
from standard_serverless.admin import AdminContext
from tenant_security.http import HttpError
from orders_api.dynamo_fulfillment import OrderFulfillmentService
from test_dynamo_confirmation import Memory, COMPANY, ACTOR, ORDER, BRANCH, TENANT


PRODUCT, RESERVATION = str(uuid4()), str(uuid4())


class FulfillmentTests(TestCase):
    def setUp(self):
        self.store, self.finance, self.denied = Memory(), False, set()
        self.context = AdminContext(self.store, ACTOR, str(uuid4()),
            lambda actor, tenant, company, module, permission, node: permission not in self.denied)
        self.service = OrderFulfillmentService(self.context, lambda tenant, company: self.finance)
        order = self.store.rows['operaciones.pedidos'][0]
        order.update(reserva_inventario_ref=RESERVATION, entrega_snapshot={}, metodo_entrega_snapshot={'type': 'PICKUP'})
        scope = {'tenant_id': TENANT, 'empresa_id': COMPANY}
        self.store.rows.update({
            'catalogo.reservas_inventario': [{**scope, 'id': RESERVATION, 'nodo_id': BRANCH, 'estado': 'ACTIVE'}],
            'catalogo.reserva_inventario_lineas': [{**scope, 'reserva_id': RESERVATION, 'nodo_id': BRANCH,
                                                  'producto_id': PRODUCT, 'cantidad': Decimal('2')}],
            'catalogo.inventarios': [{**scope, 'nodo_id': BRANCH, 'producto_id': PRODUCT, 'existencia': Decimal('10'),
                                     'reservado': Decimal('2'), 'disponible': Decimal('8'), 'version': 1}]})
        self.cancel_payload = {'version': 1, 'reason': 'CUSTOMER_REQUEST', 'detail': 'Customer cancelled'}

    def cancel(self):
        return self.service.cancel(COMPANY, ORDER, self.cancel_payload, 'cancel-1')

    def ready(self):
        order = self.store.rows['operaciones.pedidos'][0]
        order.update(estado='READY')
        self.store.rows['catalogo.reservas_inventario'][0]['estado'] = 'COMMITTED'
        self.store.rows['catalogo.inventarios'][0].update(existencia=Decimal('8'), reservado=Decimal('0'))

    def test_cancel_pending_releases_without_restoring_extra_stock(self):
        result = self.cancel()
        self.assertEqual(result['inventory']['status'], 'RELEASED')
        stock = self.store.rows['catalogo.inventarios'][0]
        self.assertEqual((stock['existencia'], stock['reservado'], stock['disponible']), (10, 0, 10))
        self.assertEqual(self.cancel(), result)
        self.assertEqual(len(self.store.commits), 1)

    def test_cancel_ready_restocks_exactly_once_and_cancels_preparation(self):
        self.ready()
        self.store.rows['operaciones.preparaciones'] = [{'tenant_id': TENANT, 'empresa_id': COMPANY,
            'pedido_id': ORDER, 'estado': 'COMPLETED', 'version': 3}]
        result = self.cancel()
        self.assertEqual(result['inventory']['status'], 'REVERSED')
        self.assertEqual(self.store.rows['catalogo.inventarios'][0]['existencia'], 10)
        self.assertEqual(self.store.rows['operaciones.preparaciones'][0]['estado'], 'CANCELLED')
        self.assertEqual(self.cancel(), result)
        self.assertEqual(self.store.rows['catalogo.inventarios'][0]['existencia'], 10)

    def test_cancel_keeps_reviewed_payment_for_refund_trace(self):
        self.store.rows['operaciones.pedidos'][0]['pago_snapshot']['status'] = 'VALIDATED'
        result = self.cancel()
        self.assertEqual(result['order']['pago_snapshot']['status'], 'VALIDATED')
        self.assertNotIn('administracion.reembolsos_pedido', self.store.rows)

    def test_failed_delivery_and_provider_cannot_bypass_their_owning_workflow(self):
        self.ready()
        self.store.rows['operaciones.pedido_eventos'] = [{'pedido_id': ORDER, 'motivo': 'DELIVERY_FAILED',
            'estado_anterior': 'OUT_FOR_DELIVERY', 'estado_nuevo': 'READY'}]
        with self.assertRaises(StorageConflict):
            self.cancel()
        self.store.rows['operaciones.pedido_eventos'] = []
        self.store.rows['operaciones.pedidos'][0]['pago_snapshot']['method'] = 'stripe'
        with self.assertRaises(HttpError):
            self.cancel()
        self.assertFalse(self.store.commits)

    def test_cancel_stock_permission_and_transaction_failure_are_atomic(self):
        self.denied.add('catalog.inventory.reserve')
        with self.assertRaises(PermissionError):
            self.cancel()
        self.denied.clear()
        before = copy.deepcopy(self.store.rows)
        self.store.fail = True
        with self.assertRaises(StorageConflict):
            self.cancel()
        self.assertEqual(before, self.store.rows)

    def test_pickup_changes_order_and_evidence_without_consuming_stock_again(self):
        self.ready()
        before = copy.deepcopy(self.store.rows['catalogo.inventarios'])
        result = self.service.pickup(COMPANY, ORDER, 1, {'received_by': 'Customer'}, 'pickup-1')
        self.assertEqual(result['estado'], 'DELIVERED')
        self.assertEqual(result['entrega_snapshot']['pickupEvidence']['received_by'], 'Customer')
        self.assertEqual(before, self.store.rows['catalogo.inventarios'])
        self.assertEqual(result, self.service.pickup(COMPANY, ORDER, 1, {'received_by': 'Customer'}, 'pickup-1'))

    def test_pickup_cannot_deliver_a_route_or_unprepared_order(self):
        with self.assertRaises(StorageConflict):
            self.service.pickup(COMPANY, ORDER, 1, {'received_by': 'Customer'}, 'pickup-1')
        self.ready()
        self.store.rows['operaciones.pedidos'][0]['ruta_ref'] = str(uuid4())
        with self.assertRaises(StorageConflict):
            self.service.pickup(COMPANY, ORDER, 1, {'received_by': 'Customer'}, 'pickup-1')
        self.assertFalse(self.store.commits)
