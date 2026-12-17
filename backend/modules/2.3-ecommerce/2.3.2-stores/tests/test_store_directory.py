from unittest import TestCase
from uuid import uuid4

from ecommerce_api.dynamo_store_directory import StoreDirectory
from standard_serverless.admin import AdminContext
from test_dynamo_customer import ACTOR, COMPANY, MemoryStore


class StoreDirectoryTests(TestCase):
    def setUp(self):
        self.storage = MemoryStore()
        self.storage.rows['organizacion.companies'] = [
            {'id':COMPANY, 'status':'active', 'legal_name':'Salas', 'settings':{}}]
        self.identifier = str(uuid4())
        self.storage.rows['ventas_digitales.tiendas'][0]['id'] = self.identifier

    def directory(self, actor, allowed):
        context = AdminContext(self.storage, actor, str(uuid4()), lambda *_: allowed)
        return StoreDirectory(context, lambda _: {}, str.casefold)

    def test_selection_scoped_to_actor_and_company(self):
        directory = self.directory(ACTOR, True)
        self.assertIsNone(directory.selected_store(COMPANY))
        self.assertEqual(directory.select_store(COMPANY, self.identifier), self.identifier)
        self.assertEqual(directory.selected_store(COMPANY), self.identifier)
        self.assertIsNone(self.directory(str(uuid4()), True).selected_store(COMPANY))
        self.assertEqual(len(self.storage.rows['auditoria.events']), 1)
        with self.assertRaises(PermissionError):
            directory.select_store(str(uuid4()), self.identifier)
        with self.assertRaises(PermissionError):
            self.directory(ACTOR, False).select_store(COMPANY, self.identifier)
        self.assertEqual(len(self.storage.commits), 1)

    def test_configuration_commits_with_audit_and_stale_retry_cannot_overwrite(self):
        from standard_serverless.store import StorageConflict
        node = str(uuid4())
        self.storage.rows['operaciones.nodos'] = [{'id': node}]
        row = self.storage.rows['ventas_digitales.tiendas'][0]
        row.update(empresa_id=COMPANY, nodo_id=node, nombre='Store', marca={}, configuracion={},
                   modulos=[], version=1, actualizado_en='2026-12-16T00:00:00Z')
        directory = self.directory(ACTOR, True)
        payload = {'version': 1, 'changes': {'configuration': {'currency': 'EUR', 'payments': {'efectivo': True}}}}
        saved = directory.configure(COMPANY, self.identifier, payload)
        self.assertEqual(saved['version'], 2)
        self.assertEqual(saved['configuration']['currency'], 'EUR')
        self.assertEqual(directory.configure(COMPANY, self.identifier, payload)['version'], 2)
        with self.assertRaises(StorageConflict):
            directory.configure(COMPANY, self.identifier, {**payload,'name':'Conflicting'})
        self.assertEqual(len(self.storage.commits), 1)
        self.assertEqual(len(self.storage.rows['auditoria.events']), 1)

    def test_fiscal_profile_uses_authoritative_control_plane_and_replays_store(self):
        node = str(uuid4())
        self.storage.rows['operaciones.nodos'] = [{'id':node}]
        self.storage.rows['ventas_digitales.tiendas'][0].update(
            empresa_id=COMPANY,nodo_id=node,nombre='Store',marca={},configuracion={},modulos=[],
            version=1,actualizado_en='2026-12-16T00:00:00Z')
        profile=dict(legal_name='Salas Correia',trade_name='Salas',tax_identifier='pt123',
                     address='Lisboa',phone='',email='',logo_url='',primary_color='#0d174c')
        directory=self.directory(ACTOR,True)
        authoritative={}
        def update_company(company, submitted):
            authoritative.update(submitted, tax_identifier=submitted['tax_identifier'].upper())
            return dict(authoritative)
        directory.update_company_profile=update_company
        directory.read_company_profile=lambda company:dict(authoritative)
        result=directory.configure(COMPANY,self.identifier,
                                   {'version':1,'changes':{},'company_profile':profile})
        self.assertEqual(result['company_profile']['tax_identifier'],'PT123')
        self.assertEqual(directory.get(COMPANY,self.identifier)['company_profile']['legal_name'],'Salas Correia')
        self.assertEqual(len(self.storage.commits),1)
        self.assertEqual(len(self.storage.rows['auditoria.events']),1)
        self.assertEqual(self.storage.rows['organizacion.companies'][0]['legal_name'],'Salas')
        replay=directory.configure(COMPANY,self.identifier,{'version':1,'changes':{},'company_profile':profile})
        self.assertEqual(replay['company_profile']['legal_name'],'Salas Correia')
        self.assertEqual(len(self.storage.commits),1)

    def test_draft_domain_request_guards_version_and_preserves_pending_provisioning(self):
        from unittest.mock import Mock
        from standard_serverless.store import StorageConflict
        directory=self.directory(ACTOR,True)
        directory.reserve_domain=Mock()
        store=self.storage.rows['ventas_digitales.tiendas'][0]
        store.update(estado='DRAFT',version=1,nodo_id=str(uuid4()))
        result=directory.request_domain(COMPANY,self.identifier,'new.example.pt','CUSTOM',1)
        self.assertEqual(result['status'],'DNS_PENDING')
        self.assertTrue(result['primary'])
        directory.reserve_domain.assert_called_once_with(COMPANY,self.identifier,'new.example.pt')
        self.assertEqual(store['dominio'],'salascorreia.pt')
        self.assertEqual(directory.store(self.identifier)['dominio'],'new.example.pt')
        with self.assertRaises(StorageConflict):
            directory.request_domain(COMPANY,self.identifier,'other.example.pt','CUSTOM',1)
        self.assertEqual(directory.reserve_domain.call_count,1)

    def test_store_creation_reserves_domain_and_remains_draft(self):
        from unittest.mock import Mock
        node=str(uuid4())
        self.storage.rows['operaciones.nodos']=[{'id':node}]
        directory=self.directory(ACTOR,True)
        directory.reserve_domain=Mock()
        result=directory.configure(COMPANY,None,{'node_id':node,'domain':'new.example.pt',
                                                 'name':'New Store','changes':{'configuration':{'currency':'EUR'}}})
        self.assertEqual(result['status'],'DRAFT')
        self.assertEqual(result['version'],1)
        directory.reserve_domain.assert_called_once_with(COMPANY,result['id'],'new.example.pt')
        self.assertEqual(directory.get(COMPANY,result['id'])['name'],'New Store')

    def test_delete_draft_rejects_activity_and_cleans_selection(self):
        from standard_serverless.store import StorageConflict
        directory=self.directory(ACTOR,True)
        self.storage.rows['ventas_digitales.tiendas'][0].update(
            estado='DRAFT',version=1,nombre='Store',nodo_id=str(uuid4()))
        directory.select_store(COMPANY,self.identifier)
        self.storage.rows['ventas_digitales.cliente_invitaciones']=[{'tienda_id':self.identifier}]
        with self.assertRaises(StorageConflict):
            directory.delete_draft(COMPANY,self.identifier,1,'Store')
        self.assertIsNotNone(directory.store(self.identifier))
        self.storage.rows['ventas_digitales.cliente_invitaciones']=[]
        self.assertTrue(directory.delete_draft(COMPANY,self.identifier,1,'Store')['deleted'])
        self.assertEqual(self.storage.rows['plataforma.user_company_store_preferences'],[])
