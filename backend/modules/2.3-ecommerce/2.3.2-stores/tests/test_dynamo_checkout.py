from decimal import Decimal
from unittest import TestCase
from uuid import uuid4
from tenant_security.http import HttpError
from standard_serverless import Mutation
from ecommerce_api.dynamo_checkout import CheckoutService
from ecommerce_api.dynamo_customer import CustomerPortalService
from test_dynamo_customer import MemoryStore, TENANT, COMPANY, ACTOR

NODE='00000000-0000-0000-0000-000000000010'
PRODUCT='00000000-0000-0000-0000-000000000011'
METHOD='00000000-0000-0000-0000-000000000012'


class AtomicCheckoutTests(TestCase):
    def setUp(self):
        self.store=MemoryStore()
        self.store.rows['ventas_digitales.tiendas'][0].update(id='store',nodo_id=NODE,configuracion={'currency':'EUR'})
        self.store.rows['catalogo.productos']=[{'id':PRODUCT,'estado':'ACTIVE','nombre':'Product','precio':Decimal('1.005'),'atributos':{}}]
        self.store.rows['catalogo.monedas']=[{'codigo':'EUR','decimales':2}]
        self.store.rows['catalogo.inventarios']=[{'tenant_id':TENANT,'empresa_id':COMPANY,'nodo_id':NODE,'producto_id':PRODUCT,
              'existencia':Decimal('2'),'reservado':Decimal('0'),'disponible':Decimal('2'),'ventas_habilitadas':True,'version':1}]
        self.store.rows['operaciones.nodos']=[{'id':NODE,'estado':'ACTIVE'}]
        self.portal=CustomerPortalService(self.store,lambda claims:ACTOR,str(uuid4()))
        def delivery(store,node,method,destination,subtotal):
            row=self.store.get('operaciones.nodos',{'id':NODE})
            return {'snapshot':{'kind':'PICKUP','nodeId':node},'method_snapshot':{'id':METHOD,'type':'PICKUP'},'fee':Decimal('0'),
                    'guards':[Mutation('operaciones.nodos',{'id':NODE},row,row)]}
        self.service=CheckoutService(self.store,self.portal,delivery)
        self.payload={'domain':'salascorreia.pt','node_id':NODE,'delivery_method_id':METHOD,'delivery':{},'payment_method':'cash',
                      'items':[{'product_id':PRODUCT,'quantity':'1','price':'0.01'}]}
    def test_order_stock_history_audit_and_idempotency_commit_together(self):
        result=self.service.checkout({},self.payload,'checkout-1')
        self.assertEqual(result['total'],Decimal('1.01'))
        self.assertEqual(result['payment']['status'],'PENDING_COLLECTION')
        self.assertEqual(self.store.rows['catalogo.inventarios'][0]['reservado'],1)
        self.assertEqual(len(self.store.commits),1)
        tables={m.table for m in self.store.commits[0]}
        self.assertTrue({'operaciones.pedidos','operaciones.pedido_lineas','operaciones.pedido_eventos','catalogo.reservas_inventario','catalogo.movimientos_inventario','auditoria.events','plataforma.idempotency_keys'}<=tables)
        repeat=self.service.checkout({},self.payload,'checkout-1')
        self.assertEqual(repeat,result)
        self.assertEqual(len(self.store.commits),1)
    def test_checkout_accepts_full_http_key_on_replay(self):
        key = 'x' * 128
        result = self.service.checkout({}, self.payload, key)
        self.assertEqual(self.service.checkout({}, self.payload, key), result)
        with self.assertRaises(HttpError):
            self.service.checkout({}, self.payload, key + 'x')
        self.assertEqual(len(self.store.commits), 1)

    def test_failed_transaction_leaves_no_partial_order_or_reservation(self):
        def fail(mutations,token): raise RuntimeError('Concurrent stock change')
        self.store.transact=fail
        with self.assertRaises(RuntimeError):self.service.checkout({},self.payload,'checkout-1')
        self.assertEqual(self.store.rows['catalogo.inventarios'][0]['reservado'],0)
        self.assertEqual(len(self.store.rows['operaciones.pedidos']),1)
    def test_international_transfer_without_reference_stays_pending(self):
        config=self.store.rows['ventas_digitales.tiendas'][0]['configuracion']
        config.update(payments={'transferencia':True},paymentDetails={'bankTransfer':{'schemaVersion':2,'accountHolder':'Salas','accountDetails':'IBAN PT sample','bankAddress':'Lisboa','customerInformation':'Transfer before dispatch','showOnConfirmation':True}})
        result=self.service.checkout({},{**self.payload,'payment_method':'transfer'},'checkout-2')
        self.assertEqual(result['status'],'PENDING')
        self.assertEqual(result['payment']['status'],'PENDING_VERIFICATION')
        self.assertIsNone(result['payment']['reference'])
    def test_legacy_idempotency_is_not_reinterpreted_as_new_checkout(self):
        self.store.rows['plataforma.idempotency_keys']=[{'idempotency_key':'legacy','actor_user_id':ACTOR,'request_tenant_id':TENANT,
             'operation':'digital_sales.storefront.checkout','request_fingerprint':'sql-hash'}]
        with self.assertRaises(HttpError):self.service.checkout({},self.payload,'legacy')
        self.assertFalse(self.store.commits)

    def test_stripe_order_reserves_stock_without_confirming_or_collecting_payment(self):
        self.store.rows['ventas_digitales.tiendas'][0]['configuracion']['paymentProviders']={'stripe':{'enabled':True}}
        result=self.service.checkout({},{**self.payload,'payment_method':'stripe'},'stripe-order')
        order=self.store.get('operaciones.pedidos',{'id':result['id']})
        self.assertEqual(order['estado'],'PENDING')
        self.assertEqual(order['pago_snapshot'],{'method':'stripe','status':'PENDING_PAYMENT','provider':'stripe','environment':'test'})
        self.assertEqual(self.store.rows['catalogo.inventarios'][0]['reservado'],1)
        self.assertFalse(self.store.rows.get('integraciones.proveedor_pago_intentos'))
