import json,unittest
from unittest.mock import Mock
from nodes_api.handler import HttpError,_request,_sql_error
from nodes_api.repository import NodesRepository
COMPANY='10000000-0000-0000-0000-000000000001';NODE='20000000-0000-0000-0000-000000000001'
def event(method='GET',node=None,body=None,path=''):
    params={'company_id':COMPANY};
    if node:params['node_id']=node
    return {'requestContext':{'http':{'method':method,'path':path}},'pathParameters':params,'body':json.dumps(body or {})}
class NodesApiTests(unittest.TestCase):
    def test_list(self):
        repo=Mock();repo.list.return_value=[];self.assertEqual(_request(event(),repo),(200,{'items':[]}))
    def test_configure_existing_branch(self):
        repo=Mock();repo.configure.return_value={'id':NODE};self.assertEqual(_request(event('PUT',NODE,{'accepts_orders':True}),repo)[0],200)
    def test_create_node(self):
        repo=Mock();repo.create.return_value={'id':NODE};request=event('POST',body={'code':'CART','name':'Cartanal','branch_type':'store','country_code':'VE'});request['headers']={'Idempotency-Key':'node-1'}
        self.assertEqual(_request(request,repo)[0],201)
    def test_archive_and_delete(self):
        repo=Mock();repo.archive.return_value={'id':NODE,'status':'ARCHIVED'}
        self.assertEqual(_request(event('POST',NODE,{'version':2,'reason':'Cierre autorizado'},f'/v1/companies/{COMPANY}/nodes/{NODE}/archive'),repo)[0],200)
        repo.delete.return_value={'id':NODE,'deleted':True};self.assertEqual(_request(event('DELETE',NODE,{'version':1}),repo)[0],200)
    def test_restore_archived_node(self):
        repo=Mock();repo.restore.return_value={'id':NODE,'status':'DRAFT','accepts_orders':False}
        response=_request(event('POST',NODE,{'version':3,'reason':'Reapertura autorizada'},f'/v1/companies/{COMPANY}/nodes/{NODE}/restore'),repo)
        self.assertEqual(response[0],200);repo.restore.assert_called_once_with(COMPANY,NODE,{'version':3,'reason':'Reapertura autorizada'})
    def test_maps_duplicate_and_referenced_nodes_as_conflicts(self):
        duplicate=Exception();duplicate.sqlstate='23505';referenced=Exception();referenced.sqlstate='23503'
        self.assertEqual((_sql_error(duplicate).status,_sql_error(duplicate).code),(409,'conflict'))
        self.assertEqual((_sql_error(referenced).status,_sql_error(referenced).code),(409,'referenced_node'))
    def test_repository_uses_explicit_create_signature(self):
        connection=Mock();connection.execute.return_value.fetchone.return_value={'value':{'id':NODE}}
        NodesRepository(connection).create(COMPANY,{'code':'CART'},'create-node')
        self.assertIn('%s::uuid,%s::jsonb,%s::varchar',connection.execute.call_args.args[0])
    def test_configure_geocoded_location(self):
        repo=Mock();repo.configure.return_value={'id':NODE};payload={'location':{'address':'Cartanal, Miranda','latitude':10.18,'longitude':-66.54}}
        self.assertEqual(_request(event('PUT',NODE,payload),repo)[0],200)
    def test_rejects_incomplete_location(self):
        with self.assertRaises(HttpError) as raised:
            _request(event('PUT',NODE,{'location':{'address':'Cartanal','latitude':10.18}}),Mock())
        self.assertEqual(raised.exception.code,'invalid_location')
    def test_configure_working_hours(self):
        repo=Mock();repo.configure.return_value={'id':NODE}
        payload={'opening_time':'08:00','closing_time':'18:00'}
        self.assertEqual(_request(event('PUT',NODE,payload),repo)[0],200)
        repo.configure.assert_called_once_with(COMPANY,NODE,payload)
    def test_rejects_invalid_working_hours(self):
        for payload in ({'opening_time':'18:00','closing_time':'08:00'},{'opening_time':'08:00'},{'opening_time':'8:00','closing_time':'18:00'}):
            with self.subTest(payload=payload),self.assertRaises(HttpError) as raised:
                _request(event('PUT',NODE,payload),Mock())
            self.assertEqual(raised.exception.code,'invalid_working_hours')
    def test_transition_contract(self):
        with self.assertRaises(HttpError):_request(event('POST',NODE,{'status':'ACTIVE'},f'/v1/companies/{COMPANY}/nodes/{NODE}/transitions'),Mock())
if __name__=='__main__':unittest.main()
