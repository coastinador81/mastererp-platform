import copy
from decimal import Decimal
from unittest import TestCase
from uuid import uuid4

from standard_serverless import StorageConflict
from standard_serverless.admin import AdminContext
from tenant_security.http import HttpError
from orders_api.dynamo_returns import OrderReturnService
from test_dynamo_confirmation import Memory, COMPANY, ACTOR, ORDER, BRANCH, TENANT


PRODUCT, LINE = str(uuid4()), str(uuid4())


class ReturnTests(TestCase):
    def setUp(self):
        self.store, self.denied = Memory(), set()
        self.context = AdminContext(self.store, ACTOR, str(uuid4()),
            lambda actor, tenant, company, module, permission, node: permission not in self.denied)
        self.service = OrderReturnService(self.context)
        self.store.rows['operaciones.pedidos'][0]['estado'] = 'DELIVERED'
        scope = {'tenant_id': TENANT, 'empresa_id': COMPANY}
        self.store.rows.update({'operaciones.pedido_lineas': [{**scope, 'id': LINE, 'pedido_id': ORDER,
            'producto_id': PRODUCT, 'cantidad': Decimal('2'), 'posicion': 1}],
            'operaciones.nodos': [{**scope, 'id': BRANCH, 'estado': 'ACTIVE'}],
            'catalogo.inventarios': [{**scope, 'nodo_id': BRANCH, 'producto_id': PRODUCT, 'version': 1,
                'existencia': Decimal('8'), 'reservado': Decimal('0'), 'disponible': Decimal('8')}]})

    def request(self, amount=1, key='return-1'):
        return self.service.request(COMPANY, ORDER, [{'order_item_id': LINE, 'quantity': amount}], 'Return requested', key)

    def authorized(self, amount=1, key='return-1'):
        result = self.request(amount, key)
        return self.service.decide(COMPANY, result['case']['id'], 1, 'AUTHORIZED', 'Store accepted return')

    def receive(self, result, received=1, restocked=1, condition='SELLABLE'):
        return self.service.receive(COMPANY, result['case']['id'], 2, BRANCH,
            [{'return_item_id': result['items'][0]['id'], 'received_quantity': received,
              'restocked_quantity': restocked, 'condition': condition}], 'Goods physically received')

    def test_request_authorize_receive_restocks_exactly_once(self):
        result = self.authorized('1.25')
        received = self.receive(result, '1.25', '1.25')
        self.assertEqual(received['case']['estado'], 'RECEIVED')
        self.assertEqual(self.store.rows['catalogo.inventarios'][0]['existencia'], Decimal('9.25'))
        with self.assertRaises(StorageConflict):
            self.receive(result, '1.25', '1.25')
        self.assertEqual(len(self.store.rows['catalogo.movimientos_inventario']), 1)

    def test_damaged_goods_can_be_received_without_sellable_stock(self):
        result = self.authorized()
        with self.assertRaises(StorageConflict):
            self.receive(result, 1, 1, 'DAMAGED')
        received = self.receive(result, 1, 0, 'DAMAGED')
        self.assertEqual(received['case']['estado'], 'RECEIVED')
        self.assertEqual(self.store.rows['catalogo.inventarios'][0]['existencia'], 8)
        self.assertNotIn('catalogo.movimientos_inventario', self.store.rows)

    def test_other_authorized_cases_are_rechecked_at_decision(self):
        first = self.request(2, 'return-1')
        second = self.request(2, 'return-2')
        self.service.decide(COMPANY, first['case']['id'], 1, 'AUTHORIZED', 'Accepted first')
        with self.assertRaises(StorageConflict):
            self.service.decide(COMPANY, second['case']['id'], 1, 'AUTHORIZED', 'Accepted second')
        self.assertEqual(self.store.get('operaciones.devoluciones_pedido', {'id': second['case']['id']})['estado'], 'REQUESTED')

    def test_receipt_failure_preserves_case_lines_and_stock(self):
        result = self.authorized()
        before = copy.deepcopy(self.store.rows)
        self.store.fail = True
        with self.assertRaises(StorageConflict):
            self.receive(result)
        self.assertEqual(self.store.rows, before)

    def test_request_replay_and_full_128_character_key(self):
        first = self.request(1, 'k' * 128)
        self.assertEqual(first, self.request(1, 'k' * 128))
        self.assertEqual(len(self.store.commits), 1)
        with self.assertRaises(StorageConflict):
            self.request(2, 'k' * 128)

    def test_not_delivered_foreign_duplicate_and_invalid_quantities_never_write(self):
        self.store.rows['operaciones.pedidos'][0]['estado'] = 'READY'
        with self.assertRaises(StorageConflict):
            self.request()
        self.store.rows['operaciones.pedidos'][0]['estado'] = 'DELIVERED'
        for value in (True, 'NaN', '-1', '0', '0.0000001'):
            with self.assertRaises(HttpError):
                self.request(value)
        with self.assertRaises(StorageConflict):
            self.service.request(COMPANY, ORDER, [{'order_item_id': LINE, 'quantity': 1}] * 2, 'Duplicate item', 'duplicate')
        with self.assertRaises(PermissionError):
            self.service.request(ACTOR, ORDER, [{'order_item_id': LINE, 'quantity': 1}], 'Foreign company', 'foreign')
        self.assertFalse(self.store.commits)

    def test_restock_aggregates_presentations_of_the_same_product(self):
        second_line = str(uuid4())
        self.store.rows['operaciones.pedido_lineas'].append({**self.store.rows['operaciones.pedido_lineas'][0], 'id': second_line, 'posicion': 2})
        requested = self.service.request(COMPANY, ORDER, [{'order_item_id': LINE, 'quantity': 1},
            {'order_item_id': second_line, 'quantity': 1}], 'Two presentations', 'two-lines')
        authorized = self.service.decide(COMPANY, requested['case']['id'], 1, 'AUTHORIZED', 'Accepted both')
        result = self.service.receive(COMPANY, authorized['case']['id'], 2, BRANCH,
            [{'return_item_id': row['id'], 'received_quantity': 1, 'restocked_quantity': 1, 'condition': 'SELLABLE'} for row in authorized['items']],
            'Received both presentations')
        self.assertEqual(result['case']['estado'], 'RECEIVED')
        self.assertEqual(self.store.rows['catalogo.inventarios'][0]['existencia'], 10)
        self.assertEqual(len(self.store.rows['catalogo.movimientos_inventario']), 1)

    def test_inventory_receipt_permission_is_required(self):
        result = self.authorized()
        self.denied.add('catalog.inventory.returns.receive')
        with self.assertRaises(PermissionError):
            self.receive(result)
        self.assertEqual(self.store.rows['catalogo.inventarios'][0]['existencia'], 8)

    def test_return_projection_preserves_items_and_immutable_history(self):
        case = self.authorized()
        self.receive(case)
        result = self.service.read(COMPANY, ORDER, case['case']['id'])
        self.assertEqual(result['status'], 'RECEIVED')
        self.assertEqual([event['status'] for event in result['history']], ['REQUESTED', 'AUTHORIZED', 'RECEIVED'])
        self.assertEqual(result['items'][0]['restocked_quantity'], 1)
        self.assertEqual(result['version'], 3)
        self.denied.add('operations.returns.read')
        with self.assertRaises(PermissionError):
            self.service.read(COMPANY, ORDER)

    def financial_records(self, case):
        refund, credit, origin, movement, customer = [str(uuid4()) for _ in range(5)]
        self.store.rows['operaciones.pedidos'][0]['cliente_id'] = customer
        self.store.rows['administracion.operaciones_tesoreria'] = [{'id': refund, 'tipo': 'pago',
            'tercero_id': customer, 'origen_sistema': 'order_return', 'referencia_externa': case['case']['id']}]
        self.store.rows['administracion.movimientos_tesoreria'] = [{'id': movement, 'operacion_id': refund, 'sentido': 'salida'}]
        self.store.rows['administracion.documentos'] = [
            {'id': credit, 'clase': 'credito_cliente', 'cerrado': True, 'tercero_id': customer,
             'origen_sistema': 'order_return', 'referencia_externa': case['case']['id'], 'documento_origen_id': origin},
            {'id': origin, 'clase': 'factura_cliente', 'referencia_externa': ORDER}]
        return refund, credit

    def test_finance_settlement_requires_actual_refund_and_sealed_credit_note(self):
        from orders_api.dynamo_return_settlement import ReturnSettlementService
        case = self.receive(self.authorized())
        refund, credit = self.financial_records(case)
        service = ReturnSettlementService(self.context)
        self.store.rows['administracion.documentos'][0]['cerrado'] = False
        with self.assertRaises(StorageConflict):
            service.settle(COMPANY, case['case']['id'], 3, refund, credit, 'Real financial records')
        self.store.rows['administracion.documentos'][0]['cerrado'] = True
        result = service.settle(COMPANY, case['case']['id'], 3, refund, credit, 'Real financial records')
        self.assertEqual(result['case']['estado'], 'COMPLETED')
        self.assertEqual(result['case']['referencia_reembolso'], refund)
        self.assertEqual(self.store.rows['catalogo.inventarios'][0]['existencia'], 9)

    def test_free_text_and_unrelated_financial_references_cannot_close_a_return(self):
        from orders_api.dynamo_return_settlement import ReturnSettlementService
        case = self.receive(self.authorized())
        refund, credit = self.financial_records(case)
        service = ReturnSettlementService(self.context)
        with self.assertRaises(ValueError):
            service.settle(COMPANY, case['case']['id'], 3, 'A transfer was made', credit, 'Free-text reference')
        self.store.rows['administracion.movimientos_tesoreria'][0]['sentido'] = 'entrada'
        with self.assertRaises(StorageConflict):
            service.settle(COMPANY, case['case']['id'], 3, refund, credit, 'Wrong movement direction')
        self.assertEqual(self.store.get('operaciones.devoluciones_pedido', {'id': case['case']['id']})['estado'], 'RECEIVED')
