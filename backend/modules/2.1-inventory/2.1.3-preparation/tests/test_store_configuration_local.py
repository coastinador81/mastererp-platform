"""Store concurrency against real DynamoDB Local; fiscal service is simulated."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from threading import Barrier
from unittest import TestCase, skipUnless
from uuid import uuid4
from standard_serverless.admin import AdminContext
from standard_serverless.store import Mutation, StorageConflict
from ecommerce_api.dynamo_store_directory import StoreDirectory
import test_dynamo_preparation_local as local
from test_dynamo_preparation import ACTOR, COMPANY, NODE


@skipUnless(local.ENDPOINT, 'Requires isolated DynamoDB Local')
class StoreConfigurationLocalTests(TestCase):
    def setUp(self):
        local.DynamoLocalPreparationTests.setUp(self)
        self.identifier=str(uuid4())
        stamp='2026-12-17T00:00:00Z'
        row={'id':self.identifier,'tenant_id':self.store.scope.tenant_id,'empresa_id':COMPANY,
             'nodo_id':NODE,'dominio':'salascorreia.pt','nombre':'Salas','estado':'ACTIVE',
             'marca':{},'configuracion':{},'modulos':[],'version':1,'actualizado_en':stamp}
        self.store.transact([Mutation('ventas_digitales.tiendas',{'id':self.identifier},None,row)],uuid4().hex)
        self.fiscal={'legal_name':'Salas','trade_name':'','tax_identifier':'','address':'',
                     'phone':'','email':'','logo_url':'','primary_color':''}

    def directory(self):
        directory=StoreDirectory(AdminContext(self.store,ACTOR,str(uuid4()),lambda *_:True),
                                 lambda _:deepcopy(self.fiscal),str.casefold)
        def update(company, profile):
            self.fiscal.update(profile)
            return deepcopy(self.fiscal)
        directory.update_company_profile=update
        return directory

    def test_two_concurrent_store_commands_have_one_winner_and_one_audit(self):
        barrier=Barrier(2)
        original=self.store.transact
        def transact(changes, token):
            barrier.wait(timeout=10)
            return original(changes,token)
        self.store.transact=transact
        def save(name):
            try:
                return self.directory().configure(COMPANY,self.identifier,
                         {'version':1,'name':name,'changes':{}})['name']
            except StorageConflict:
                return 'conflict'
        with ThreadPoolExecutor(max_workers=2) as pool:
            results=list(pool.map(save,['First','Second']))
        self.assertEqual(results.count('conflict'),1)
        self.assertEqual(len(self.store.query('runtime.store_configuration_commands')),1)
        audits=[row for row in self.store.query('auditoria.events')
                if row['action']=='digital_sales.ecommerce.configure']
        self.assertEqual(len(audits),1)
        self.assertEqual(self.directory().store(self.identifier)['version'],2)

    def test_sql_commit_failure_requires_refresh_and_cannot_silently_replay_fiscal_change(self):
        directory=self.directory()
        old=deepcopy(self.fiscal)
        submitted={**old,'legal_name':'Updated'}
        payload={'version':1,'changes':{},'company_profile':submitted}
        directory.configure(COMPANY,self.identifier,payload)
        # Simulate rollback of Uonify's SQL transaction after the Dynamo commit.
        self.fiscal=old
        with self.assertRaises(StorageConflict):
            directory.configure(COMPANY,self.identifier,payload)
        self.assertEqual(directory.store(self.identifier)['version'],2)
        directory.configure(COMPANY,self.identifier,{**payload,'version':2})
        self.assertEqual(self.fiscal['legal_name'],'Updated')
        self.assertEqual(directory.store(self.identifier)['version'],3)
        self.assertEqual(directory.configure(COMPANY,self.identifier,{**payload,'version':2})['version'],3)
        self.assertEqual(len(self.store.query('runtime.store_configuration_commands')),2)
