from decimal import Decimal
from uuid import uuid4
import copy
from unittest import TestCase

from standard_serverless import StorageConflict
from tenant_security.http import HttpError
from orders_api.dynamo_failed_delivery import FailedDeliveryReceiptService
from test_dynamo_fulfillment import FulfillmentTests, COMPANY, ORDER, PRODUCT


class FailedReceiptTests(TestCase):
    def setUp(self):
        FulfillmentTests.setUp(self)
        self.service = FailedDeliveryReceiptService(self.context, lambda t, c: self.finance)
        FulfillmentTests.ready(self)
        self.store.rows['operaciones.pedido_eventos'] = [{'pedido_id': ORDER, 'motivo': 'DELIVERY_FAILED',
            'estado_anterior': 'OUT_FOR_DELIVERY', 'estado_nuevo': 'READY'}]

    def receive(self, version, sellable=0, damaged=0, lost=0, key=None):
        return self.service.receive(COMPANY, ORDER, {'version': version, 'detail': 'Recibido en almacén',
            'return_items': [{'product_id': PRODUCT, 'sellable': Decimal(sellable),
                             'damaged': Decimal(damaged), 'lost': Decimal(lost)}]}, key or f'receipt-{version}')

    def test_partial_receipts_restock_only_sellable_then_close_once(self):
        result = self.receive(1, sellable=1)
        self.assertEqual(result['estado'], 'READY')
        self.assertEqual(self.store.rows['catalogo.inventarios'][0]['existencia'], 9)
        self.assertEqual(self.receive(1, sellable=1), result)
        result = self.receive(2, damaged=Decimal('0.5'), lost=Decimal('0.5'))
        self.assertEqual(result['estado'], 'CANCELLED')
        self.assertEqual(self.store.rows['catalogo.inventarios'][0]['existencia'], 9)
        self.assertEqual(self.store.rows['catalogo.reservas_inventario'][0]['estado'], 'REVERSED')
        self.assertEqual(len(self.store.rows['operaciones.recepciones_entrega_fallida']), 2)

    def test_overreceipt_permissions_and_failure_never_partially_write(self):
        before = copy.deepcopy(self.store.rows)
        with self.assertRaises(StorageConflict):
            self.receive(1, sellable=3)
        self.denied.add('catalog.inventory.returns.receive')
        with self.assertRaises(PermissionError):
            self.receive(1, sellable=1)
        self.denied.clear()
        self.store.fail = True
        with self.assertRaises(StorageConflict):
            self.receive(1, sellable=1)
        self.assertEqual(self.store.rows, before)

    def test_paid_provider_receipt_preserves_payment_and_marks_refund_review(self):
        self.store.rows['operaciones.pedidos'][0]['pago_snapshot'].update(method='stripe', status='PAID')
        result = self.receive(1, sellable=2)
        self.assertEqual(result['pago_snapshot']['status'], 'PAID')
        self.assertTrue(self.store.rows['auditoria.events'][-1]['metadata']['refund_review'])
