import json
import unittest
from contextlib import contextmanager
from unittest.mock import patch
import purchase_suggestions as api

T='00011402-0000-0000-0000-000000000001'
C='00011403-0000-0000-0000-000000000001'
ID='00011410-0000-0000-0000-000000000001'
class SuggestionAdapterTests(unittest.TestCase):
    def event(self,method='GET',suffix='',body=None):
        return {'rawPath':'/v1/administration/compras/sugerencias'+suffix,
                'requestContext':{'http':{'method':method}},'headers':{'X-MasterERP-Tenant-Id':T,'Idempotency-Key':'qa-114'},
                'queryStringParameters':{'company_id':C} if method=='GET' else {},'body':json.dumps(body) if body is not None else None}
    def invoke(self,event,answer=None,fail=None):
        calls=[]
        class Connection:
            def run(self,sql,**params):
                calls.append((sql,params))
                if 'sugerencia_compra_comando' in sql or 'sugerencias_compra_leer' in sql:
                    if fail:raise Exception(fail)
                    return [[answer if answer is not None else []]]
                return [[None]]
        @contextmanager
        def connection(**kwargs):yield Connection()
        with patch.object(api,'authenticated_identity',return_value=('issuer','subject')),patch.object(api,'_set_actor',return_value='00011401-0000-0000-0000-000000000001'),patch.object(api,'application_connection',connection):
            return api.handle(event,None),calls
    def test_no_auth_never_connects(self):
        with patch.object(api,'authenticated_identity',side_effect=api.AccessError(401,'authentication_required')),patch.object(api,'application_connection') as db:
            self.assertEqual(api.handle(self.event(),None)['statusCode'],401);db.assert_not_called()
    def test_list_is_parameterized(self):
        result,calls=self.invoke(self.event());self.assertEqual(result['statusCode'],200)
        self.assertEqual(calls[-1][1]['company'],C);self.assertIn(':company',calls[-1][0]);self.assertEqual(json.loads(result['body'])['data']['items'],[])
    def test_create_requires_key_and_forwards_only_payload(self):
        result,calls=self.invoke(self.event('POST',body={'company_id':C,'payload':{'date':'2026-11-26'}}),{'id':ID,'replayed':False})
        self.assertEqual(result['statusCode'],201);self.assertEqual(calls[-1][1]['action'],'create');self.assertEqual(calls[-1][1]['key'],'qa-114')
    def test_approve_uses_version_and_controlled_command(self):
        result,calls=self.invoke(self.event('POST','/'+ID+'/aprobar',{'company_id':C,'version':2,'payload':{}}),{'id':ID,'orderId':ID,'replayed':False})
        self.assertEqual(result['statusCode'],200);self.assertEqual(calls[-1][1]['action'],'approve');self.assertEqual(calls[-1][1]['version'],2)
    def test_delete_is_logical_cancel(self):
        result,calls=self.invoke(self.event('DELETE','/'+ID,{'company_id':C,'version':1}),{'id':ID,'status':'cancelada','replayed':False})
        self.assertEqual(result['statusCode'],200);self.assertEqual(calls[-1][1]['action'],'cancel')
    def test_invalid_version_and_missing_key_are_rejected(self):
        for version in (None,True,0,9223372036854775808):
            result,calls=self.invoke(self.event('POST','/'+ID+'/aprobar',{'company_id':C,'version':version}))
            self.assertEqual(result['statusCode'],400);self.assertEqual(calls,[])
        event=self.event('POST',body={'company_id':C});del event['headers']['Idempotency-Key']
        self.assertEqual(self.invoke(event)[0]['statusCode'],400)
    def test_sql_denials_and_conflicts_are_sanitized(self):
        for sqlstate,status in [('42501',403),('40001',409),('23505',409)]:
            result,_=self.invoke(self.event('POST','/'+ID+'/aprobar',{'company_id':C,'version':1}),fail={'C':sqlstate,'M':'sensitive-marker'})
            self.assertEqual(result['statusCode'],status);self.assertNotIn('sensitive-marker',result['body'])

if __name__=='__main__':unittest.main()
