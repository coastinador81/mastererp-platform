import copy
import unittest
from decimal import Decimal
from uuid import uuid4
from tenant_security.http import HttpError
from ecommerce_api.dynamo_customer import CustomerPortalService

TENANT='672a0493-5912-4a0d-8059-476f3289d631'
COMPANY='8eea4288-9bfb-4968-87a4-b04ccc4203c4'
ACTOR='00000000-0000-0000-0000-000000000001'
CUSTOMER='00000000-0000-0000-0000-000000000002'
ORDER='00000000-0000-0000-0000-000000000003'


class MemoryStore:
    def __init__(self):
        from types import SimpleNamespace
        self.scope=SimpleNamespace(tenant_id=TENANT,company_id=COMPANY)
        self.rows={
            'ventas_digitales.tiendas':[{'dominio':'salascorreia.pt','estado':'ACTIVE'}],
            'ventas_digitales.cliente_identidades':[{'tenant_id':TENANT,'empresa_id':COMPANY,'user_id':ACTOR,'cliente_id':CUSTOMER}],
            'catalogo.terceros':[{'id':CUSTOMER,'nombre':'Test','codigo':'C1','version':1}],
            'operaciones.pedidos':[{'id':ORDER,'cliente_id':CUSTOMER,'version':1,'estado':'PENDING','numero':'ORD-TEST','moneda':'EUR','total':Decimal('2.01'),'entrega_snapshot':{},'pago_snapshot':{'method':'transfer','status':'PENDING_VERIFICATION'},'creado_en':'2026-12-16T00:00:00Z','actualizado_en':'2026-12-16T00:00:00Z'}]}
        self.commits=[]
    def query(self,table): return copy.deepcopy(self.rows.get(table,[]))
    def get(self,table,key):
        return next((copy.deepcopy(row) for row in self.rows.get(table,[]) if all(row.get(k)==v for k,v in key.items())),None)
    def transact(self,mutations,token):
        for mutation in mutations:
            if self.get(mutation.table,mutation.key)!=mutation.before: raise RuntimeError('Conflict')
        for mutation in mutations:
            rows=self.rows.setdefault(mutation.table,[])
            rows[:]=[r for r in rows if not all(r.get(k)==v for k,v in mutation.key.items())]
            if mutation.after is not None: rows.append(copy.deepcopy(mutation.after))
        self.commits.append(mutations)


class CustomerTests(unittest.TestCase):
    def setUp(self):
        self.store=MemoryStore()
        self.service=CustomerPortalService(self.store,lambda claims:ACTOR,str(uuid4()),lambda:'2026-12-16T00:00:00+00:00')
    def test_report_never_settles_payment_and_retry_is_idempotent(self):
        result=self.service.report_customer_payment({},'salascorreia.pt',ORDER,1,'PT-ABC','Global bank','key')
        self.assertEqual(result['status'],'PENDING')
        self.assertEqual(result['payment']['status'],'PENDING_VERIFICATION')
        self.assertEqual(result['payment']['customerBank'],'Global bank')
        self.service.report_customer_payment({},'salascorreia.pt',ORDER,1,'PT-ABC','Global bank','key')
        self.assertEqual(len(self.store.commits),1)
        self.assertTrue(any(m.table=='auditoria.events' for m in self.store.commits[0]))
    def test_other_customer_cannot_read_or_report_order(self):
        self.store.rows['operaciones.pedidos'][0]['cliente_id']=str(uuid4())
        with self.assertRaises(HttpError): self.service.customer_read({},'salascorreia.pt','orders',ORDER)
        with self.assertRaises(HttpError): self.service.report_customer_payment({},'salascorreia.pt',ORDER,1,'REF','','key')
        self.assertFalse(self.store.commits)
    def test_final_states_stale_version_and_paid_status_rejected(self):
        for state in ['CONFIRMED','CANCELLED','DELIVERED']:
            self.store.rows['operaciones.pedidos'][0]['estado']=state
            with self.assertRaises(HttpError): self.service.report_customer_payment({},'salascorreia.pt',ORDER,1,'REF','','key')
        self.store.rows['operaciones.pedidos'][0]['estado']='PENDING'
        with self.assertRaises(HttpError): self.service.report_customer_payment({},'salascorreia.pt',ORDER,2,'REF','','key')
        self.store.rows['operaciones.pedidos'][0]['pago_snapshot']['status']='PAID'
        with self.assertRaises(HttpError): self.service.report_customer_payment({},'salascorreia.pt',ORDER,1,'REF','','key')
    def test_duplicate_reference_cannot_be_reassigned(self):
        self.store.rows['administracion.referencias_pago_reportadas']=[{'tenant_id':TENANT,'empresa_id':COMPANY,'referencia':'REF','pedido_id':str(uuid4())}]
        with self.assertRaises(HttpError): self.service.report_customer_payment({},'salascorreia.pt',ORDER,1,'REF','','key')
        self.assertFalse(self.store.commits)
    def test_default_address_changes_share_customer_lock_transaction(self):
        payload={'label':'Home','address':'Test street','zone':'Lisboa','latitude':'38.72','longitude':'-9.14','default':True}
        first=self.service.save_address({},'salascorreia.pt',payload)
        second=self.service.save_address({},'salascorreia.pt',payload)
        addresses=self.service.customer_read({},'salascorreia.pt','addresses')
        self.assertEqual(sum(a['default'] for a in addresses),1)
        self.assertEqual(addresses[0]['id'],second['id'])
        self.assertTrue(any(m.table=='runtime.address_books' for m in self.store.commits[-1]))
        with self.assertRaises(HttpError): self.service.save_address({},'salascorreia.pt',{**payload,'version':0},first['id'])
    def test_invalid_coordinate_and_foreign_domain_never_write(self):
        with self.assertRaises(HttpError): self.service.save_address({},'salascorreia.pt',{'label':'Home','address':'Test street','zone':'Lisboa','latitude':'NaN','longitude':'0'})
        with self.assertRaises(HttpError): self.service.customer_read({},'other.example','profile')
        self.assertFalse(self.store.commits)


if __name__=='__main__': unittest.main()
