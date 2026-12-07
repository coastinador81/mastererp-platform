"""Local request-contract tests. Gateway identity and database doubles are tests only."""
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'backend/shared/tenant-security'),
               str(ROOT/'backend/modules/2.2-finance/2.2.1-administration/shared')]
import parties

ACTOR = '00000001-0000-0000-0000-000000000001'
TENANT = '00000002-0000-0000-0000-000000000001'
COMPANY = '00000003-0000-0000-0000-000000000001'


class PartiesTests(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, COGNITO_ISSUER='https://unit.invalid', COGNITO_APP_CLIENT_ID='unit')
        self.env.start()
        self.addCleanup(self.env.stop)

    def event(self, method='GET'):
        return {'rawPath':'/v1/administration/clientes', 'requestContext':{'http':{'method':method},
                'authorizer':{'jwt':{'claims':{'iss':'https://unit.invalid','client_id':'unit',
                    'sub':'synthetic','token_use':'access','scope':'mastererp-dev/identity.spaces.read'}}}},
                'headers':{'x-mastererp-tenant-id':TENANT}, 'queryStringParameters':{'company_id':COMPANY}}

    def call(self, event):
        return parties.handle(event, None, role='cliente', capability='clientes')

    def test_health_has_no_database_dependency(self):
        with patch.object(parties,'application_connection') as connect:
            self.assertEqual(self.call({'rawPath':'/v1/administration/clientes/health','requestContext':{'http':{'method':'GET'}}})['statusCode'],200)
            connect.assert_not_called()

    def test_missing_authentication_is_401(self):
        event=self.event();event['requestContext'].pop('authorizer')
        self.assertEqual(self.call(event)['statusCode'],401)

    def test_invalid_input_does_not_open_connection(self):
        event=self.event('POST');event['body']=json.dumps({'company_id':COMPANY,'codigo':'x','nombre':'Name','unexpected':True})
        with patch.object(parties,'application_connection') as connect:
            self.assertEqual(self.call(event)['statusCode'],400)
            connect.assert_not_called()

    def test_keyset_pagination_and_read_transaction(self):
        event=self.event();event['queryStringParameters']['limit']='1'
        conn=MagicMock();conn.run.side_effect=[[],[[[{'id':ACTOR},{'id':TENANT}]]]]
        with patch.object(parties,'application_connection') as connect, patch.object(parties,'_set_actor',return_value=ACTOR):
            connect.return_value.__enter__.return_value=conn
            response=self.call(event)
            self.assertEqual(response['statusCode'],200)
            self.assertEqual(json.loads(response['body'])['data'],{'items':[{'id':ACTOR}],'next_cursor':ACTOR})
            connect.assert_called_once_with(write=False)

    def test_supplier_code_proposal_is_read_only(self):
        event = self.event()
        event['rawPath'] = '/v1/administration/proveedores'
        event['queryStringParameters']['proponer_codigo'] = '1'
        with patch.object(parties, 'application_connection') as connect, patch.object(parties, '_set_actor', return_value=ACTOR):
            conn = connect.return_value.__enter__.return_value
            conn.run.side_effect = [[], [['PROV-0001']]]
            result = parties.handle(event, None, role='proveedor', capability='proveedores')
            self.assertEqual(result['statusCode'], 200)
            self.assertEqual(json.loads(result['body'])['data'], {'codigo': 'PROV-0001'})
            self.assertIn('proponer_codigo_proveedor', conn.run.call_args.args[0])
            connect.assert_called_once_with(write=False)

    def test_supplier_creation_accepts_no_code_and_returns_assigned_code(self):
        event = self.event('POST')
        event['rawPath'] = '/v1/administration/proveedores'
        event['headers']['idempotency-key'] = 'supplier-create'
        event['body'] = json.dumps({'company_id': COMPANY, 'nombre': 'Proveedor QA','nodo_ids':[ACTOR],'dias_visita':{ACTOR:1}})
        for replayed, status in [(False, 201), (True, 200)]:
            with patch.object(parties, 'application_connection') as connect, patch.object(parties, '_set_actor', return_value=ACTOR):
                conn = connect.return_value.__enter__.return_value
                conn.run.side_effect = [[], [[{'id': ACTOR, 'codigo': 'PROV-0001', 'replayed': replayed}]],[[{'nodo_ids':[ACTOR],'nodos_version':1}]]]
                result = parties.handle(event, None, role='proveedor', capability='proveedores')
                self.assertEqual(result['statusCode'], status)
                self.assertEqual(json.loads(result['body'])['data']['codigo'], 'PROV-0001')
                self.assertIn('crear_proveedor_codigo_automatico', conn.run.call_args_list[-2].args[0])
                self.assertIn('proveedor_nodos_guardar',conn.run.call_args.args[0])
                connect.assert_called_once_with(write=True)

    def test_full_supplier_details_are_forwarded_atomically(self):
        event=self.event('POST');event['rawPath']='/v1/administration/proveedores'
        event['headers']['idempotency-key']='qa-details'
        details={'datos_generales':{'email':'qa@example.invalid','pais_fiscal':'VE'},
                 'contactos':[{'nombre':'QA','principal':True}],
                 'condiciones':{'plazo_pago_dias':'30','descuento_pronto_pago':'3','plazo_pronto_pago_dias':'5'}}
        event['body']=json.dumps({'company_id':COMPANY,'codigo':'QA','nombre':'QA',**details,**({'nodo_ids':[ACTOR],'dias_visita':{ACTOR:4}} if event['rawPath']=='/v1/administration/proveedores' else {})})
        conn=MagicMock();conn.run.side_effect=[[],[[{'id':ACTOR,'replayed':False}]],[[{'nodo_ids':[ACTOR],'nodos_version':1}]]]
        with patch.object(parties,'application_connection') as connect,patch.object(parties,'_set_actor',return_value=ACTOR):
            connect.return_value.__enter__.return_value=conn
            response=parties.handle(event,None,role='proveedor',capability='proveedores')
            self.assertEqual(response['statusCode'],201)
            command=conn.run.call_args_list[-2]
            self.assertIn('party_write_v2',command.args[0])
            self.assertEqual(json.loads(command.kwargs['details']),details)
            connect.assert_called_once_with(write=True)

    def test_supplier_requires_nodes_and_one_valid_visit_day_per_node(self):
        invalid=[{}, {'nodo_ids':[],'dias_visita':{}}, {'nodo_ids':[ACTOR],'dias_visita':{}},
                 {'nodo_ids':[ACTOR],'dias_visita':{ACTOR:8}}, {'nodo_ids':[ACTOR],'dias_visita':{ACTOR:True}},
                 {'nodo_ids':[ACTOR,ACTOR],'dias_visita':{ACTOR:1}}]
        for fields in invalid:
            event=self.event('POST');event['rawPath']='/v1/administration/proveedores';event['queryStringParameters']={}
            event['headers']['idempotency-key']='node-validation'
            event['body']=json.dumps({'company_id':COMPANY,'nombre':'QA supplier',**fields})
            with self.subTest(fields=fields),patch.object(parties,'application_connection') as connect:
                self.assertEqual(parties.handle(event,None,role='proveedor',capability='proveedores')['statusCode'],400)
                connect.assert_not_called()

    def test_invalid_extended_fields_are_rejected_before_connecting(self):
        examples=[{'datos_generales':{'tenant_id':TENANT}}, {'datos_generales':{'email':'invalid'}},
                  {'contactos':[{'principal':True},{'principal':True}]},
                  {'condiciones':{'descuento_pronto_pago':'3'}}, {'condiciones':{'plazo_pago_dias':'-1'}},
                  {'datos_generales':{'sitio_web':'javascript:alert(1)'}}]
        for details in examples:
            event=self.event('POST');event['headers']['idempotency-key']='qa-validation'
            event['body']=json.dumps({'company_id':COMPANY,'codigo':'QA','nombre':'QA',**details,**({'nodo_ids':[ACTOR],'dias_visita':{ACTOR:4}} if event['rawPath']=='/v1/administration/proveedores' else {})})
            with self.subTest(details=details),patch.object(parties,'application_connection') as connect:
                self.assertEqual(self.call(event)['statusCode'],400);connect.assert_not_called()

    def test_commercial_update_requires_profile_version(self):
        event=self.event('PATCH');event['rawPath']+='/'+ACTOR
        event['body']=json.dumps({'company_id':COMPANY,'codigo':'QA','nombre':'QA','version':1,'condiciones':{}})
        with patch.object(parties,'application_connection') as connect:
            self.assertEqual(self.call(event)['statusCode'],400);connect.assert_not_called()

    def test_database_errors_are_sanitized(self):
        event=self.event()
        with patch.object(parties,'application_connection') as connect:
            connect.side_effect=RuntimeError({'C':'40001','M':'sensitive sentinel'})
            response=self.call(event)
            self.assertEqual(response['statusCode'],409)
            self.assertNotIn('sensitive sentinel',response['body'])


if __name__ == '__main__':
    unittest.main()
