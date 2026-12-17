import copy
from decimal import Decimal
from types import SimpleNamespace
from unittest import TestCase
from uuid import uuid4
from standard_serverless.admin import AdminContext
from standard_serverless import StorageConflict
from products_api.dynamo_repository import DynamoProductsRepository

TENANT='00000000-0000-0000-0000-000000000001'
COMPANY='00000000-0000-0000-0000-000000000002'
ACTOR='00000000-0000-0000-0000-000000000003'


class Memory:
    scope=SimpleNamespace(tenant_id=TENANT,company_id=COMPANY)
    def __init__(self):self.rows={};self.commits=[]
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


class ProductsTests(TestCase):
    def setUp(self):
        self.store=Memory();self.allowed=True
        context=AdminContext(self.store,ACTOR,str(uuid4()),lambda *args:self.allowed)
        self.repo=DynamoProductsRepository(context,lambda value:value)
    def test_create_keeps_decimal_and_replays_without_new_product(self):
        payload={'name':'Test','price':0.01,'attributes':{}}
        first=self.repo.create(payload,'create-1');second=self.repo.create(payload,'create-1')
        self.assertEqual(first,second)
        self.assertEqual(first['price'],Decimal('0.01'))
        self.assertEqual(len(self.store.rows['catalogo.productos']),1)
        self.assertEqual(len(self.store.commits),1)
        self.assertTrue(any(m.table=='auditoria.events' for m in self.store.commits[0]))
    def test_reference_uniqueness_across_imported_and_new_products(self):
        first = self.repo.create({'name':'First', 'price':Decimal('1.25'), 'external_reference':'EXT'}, 'a'*128)
        self.store.rows.pop('runtime.product_external_references')
        with self.assertRaises(StorageConflict):
            self.repo.create({'name':'Duplicate', 'price':1, 'external_reference':'EXT'}, 'duplicate')
        self.repo.update(first['id'], {'version':1, 'external_reference':'OTHER'})
        second = self.repo.create({'name':'Second', 'price':1, 'external_reference':'EXT'}, 'second')
        with self.assertRaises(StorageConflict):
            self.repo.update(second['id'], {'version':1, 'external_reference':'OTHER'})
        self.assertEqual(len(self.store.query('catalogo.productos')), 2)

    def test_permissions_checked_on_each_request(self):
        self.allowed=False
        for operation in [lambda:self.repo.list(None,None,10),lambda:self.repo.create({'name':'Test','price':1},'key')]:
            with self.assertRaises(PermissionError):operation()
        self.assertFalse(self.store.commits)
    def test_update_rejects_stale_version_and_keeps_no_partial_change(self):
        created=self.repo.create({'name':'Test','price':1},'key')
        result=self.repo.update(created['id'],{'version':1,'name':'Updated'})
        self.assertEqual(result['version'],2)
        with self.assertRaises(StorageConflict):self.repo.update(created['id'],{'version':1,'name':'Lost update'})
        self.assertEqual(self.repo.get(created['id'])['name'],'Updated')
    def test_brand_and_category_are_required_and_guarded(self):
        from tenant_security.http import HttpError
        with self.assertRaises(HttpError):self.repo.create({'name':'Test','price':1,'brand_ref':'unknown'},'key')
        self.assertFalse(self.store.commits)
        self.store.rows['catalogo.marcas']=[{'tenant_id':TENANT,'slug':'brand','nombre':'Brand'}]
        result=self.repo.create({'name':'Test','price':1,'brand_ref':'brand'},'valid')
        self.assertEqual(result['brand_ref'],'brand')
        self.assertTrue(any(m.table=='catalogo.marcas' and m.before==m.after for m in self.store.commits[-1]))
    def test_list_returns_real_total_before_pagination(self):
        for index in range(3):self.repo.create({'name':f'Test {index}','price':1},f'key-{index}')
        page=self.repo.list(None,'Test',2,1)
        self.assertEqual(page['total'],3)
        self.assertEqual(len(page['items']),2)
