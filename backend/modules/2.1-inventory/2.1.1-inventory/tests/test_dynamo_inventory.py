import copy
from decimal import Decimal
from types import SimpleNamespace
from unittest import TestCase
from uuid import uuid4
from standard_serverless.admin import AdminContext
from standard_serverless import StorageConflict
from inventory_api.dynamo_repository import DynamoInventoryRepository

TENANT='00000000-0000-0000-0000-000000000001';COMPANY='00000000-0000-0000-0000-000000000002'
ACTOR='00000000-0000-0000-0000-000000000003';NODE='00000000-0000-0000-0000-000000000004';PRODUCT='00000000-0000-0000-0000-000000000005'


class Memory:
    scope=SimpleNamespace(tenant_id=TENANT,company_id=COMPANY)
    def __init__(self):
        self.rows={'catalogo.productos':[{'id':PRODUCT,'codigo':'P1','nombre':'Product'}],
                   'operaciones.nodos':[{'id':NODE,'estado':'ACTIVE','acepta_pedidos':True}]};self.commits=[]
    def get(self,table,key):return next((copy.deepcopy(r) for r in self.rows.get(table,[]) if all(r.get(k)==v for k,v in key.items())),None)
    def query(self,table):return copy.deepcopy(self.rows.get(table,[]))
    def transact(self,changes,token):
        for change in changes:
            if self.get(change.table,change.key)!=change.before:raise StorageConflict('Conflict')
        for change in changes:
            rows=self.rows.setdefault(change.table,[])
            rows[:]=[row for row in rows if not all(row.get(k)==v for k,v in change.key.items())]
            if change.after is not None:rows.append(copy.deepcopy(change.after))
        self.commits.append(changes)


class InventoryTests(TestCase):
    def setUp(self):
        self.store=Memory();self.allowed=True
        context=AdminContext(self.store,ACTOR,str(uuid4()),lambda *args:self.allowed)
        self.repo=DynamoInventoryRepository(context,lambda value:value)
    def stock(self):return self.repo.set_stock(COMPANY,NODE,PRODUCT,{'stock':10,'version':0,'reason':'Initial stock'},'set-1')
    def test_adjustment_idempotency_and_reservation_floor(self):
        result=self.stock();self.assertEqual(result['stock'],10)
        self.stock();self.assertEqual(len(self.store.commits),1)
        self.repo.reserve(COMPANY,NODE,{'items':[{'product_id':PRODUCT,'quantity':3}]},'reserve-1')
        with self.assertRaises(StorageConflict):self.repo.set_stock(COMPANY,NODE,PRODUCT,{'stock':2,'version':2,'reason':'Too low'},'set-2')
        self.assertEqual(self.repo.list(COMPANY,NODE,PRODUCT)['reserved'],3)
    def test_release_and_commit_are_exact_and_idempotent(self):
        self.stock()
        reservation=self.repo.reserve(COMPANY,NODE,{'items':[{'product_id':PRODUCT,'quantity':3}]},'reserve-1')
        result=self.repo.finalize(COMPANY,reservation['reservation_ref'],{'action':'COMMIT','reason':'Consumed'})
        self.assertEqual(result['status'],'COMMITTED')
        self.repo.finalize(COMPANY,reservation['reservation_ref'],{'action':'COMMIT','reason':'Retry'})
        row=self.repo.list(COMPANY,NODE,PRODUCT)
        self.assertEqual(row['stock'],Decimal('7'));self.assertEqual(row['reserved'],0)
        with self.assertRaises(StorageConflict):self.repo.finalize(COMPANY,reservation['reservation_ref'],{'action':'RELEASE','reason':'Wrong action'})
    def test_permissions_and_wrong_company_never_write(self):
        self.allowed=False
        with self.assertRaises(PermissionError):self.stock()
        self.allowed=True
        with self.assertRaises(PermissionError):self.repo.list(ACTOR,NODE)
        self.assertFalse(self.store.commits)
    def test_order_owned_reservation_cannot_be_finalized_separately(self):
        self.stock();reservation=self.repo.reserve(COMPANY,NODE,{'items':[{'product_id':PRODUCT,'quantity':3}]},'reserve-1')
        self.store.rows['operaciones.pedidos']=[{'reserva_inventario_ref':reservation['reservation_ref']}]
        with self.assertRaises(StorageConflict):self.repo.finalize(COMPANY,reservation['reservation_ref'],{'action':'COMMIT','reason':'Order owns it'})

    def test_catalog_page_includes_products_without_initialized_stock(self):
        page=self.repo.list_page(COMPANY,NODE,100,0)
        self.assertEqual(page['total'],1)
        self.assertFalse(page['items'][0]['initialized'])
        self.assertEqual(page['items'][0]['version'],0)
        self.assertEqual(page['items'][0]['stock'],0)
