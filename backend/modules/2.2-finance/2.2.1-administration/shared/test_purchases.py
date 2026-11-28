"""Adapter contract tests; DB authorization is covered by effective-role SQL/DEV tests."""
from contextlib import contextmanager
import json
import unittest
from unittest.mock import patch
import purchases


class PurchasesTest(unittest.TestCase):
    def event(self, method='GET', path='solicitudes', body=None):
        return {'rawPath': '/v1/administration/compras/' + path,
                'requestContext': {'http': {'method': method}},
                'headers': {'X-MasterERP-Tenant-Id': '00008702-0000-0000-0000-000000000001', 'Idempotency-Key': 'qa-key'},
                'queryStringParameters': {'company_id': '00008703-0000-0000-0000-000000000001'} if method == 'GET' else {},
                'body': json.dumps(body) if body else None}

    def test_existing_health(self):
        response = purchases.handle(self.event(path='health'), None)
        self.assertEqual(response['statusCode'], 200)
        self.assertEqual(json.loads(response['body']), {'status': 'ok', 'lambda': 'mastererp-dev-adm-compras'})

    def test_missing_auth_does_not_connect(self):
        with patch.object(purchases, 'authenticated_identity', side_effect=purchases.AccessError(401, 'authentication_required')), patch.object(purchases, 'application_connection') as database:
            self.assertEqual(purchases.handle(self.event(), None)['statusCode'], 401)
            database.assert_not_called()

    def test_database_deny_is_403(self):
        @contextmanager
        def denied(**kwargs):
            raise Exception({'C': '42501', 'M': 'sensitive-row-must-not-escape'})
            yield
        with patch.object(purchases, 'authenticated_identity', return_value=('issuer', 'subject')), patch.object(purchases, 'application_connection', denied):
            response = purchases.handle(self.event(), None)
            self.assertEqual(response['statusCode'], 403)
            self.assertNotIn('sensitive', response['body'])

    def test_bad_version_does_not_connect(self):
        event = self.event('PATCH', 'ordenes/00008704-0000-0000-0000-000000000001',
                           {'company_id': '00008703-0000-0000-0000-000000000001', 'version': True, 'documento': {}})
        with patch.object(purchases, 'authenticated_identity', return_value=('issuer', 'subject')), patch.object(purchases, 'application_connection') as database:
            self.assertEqual(purchases.handle(event, None)['statusCode'], 400)
            database.assert_not_called()

    def test_create_uses_existing_document_operation_contract(self):
        calls = []
        class Connection:
            def run(self, sql, **values):
                calls.append((sql, values))
                if 'purchase_write' in sql:
                    return [[{'id': '00008704-0000-0000-0000-000000000001', 'replayed': False}]]
                return [[None]]
        @contextmanager
        def connect(**kwargs):
            self.assertTrue(kwargs['write'])
            yield Connection()
        event = self.event('POST', 'solicitudes', {'company_id': '00008703-0000-0000-0000-000000000001', 'documento': {}})
        with patch.object(purchases, 'authenticated_identity', return_value=('issuer', 'subject')), patch.object(purchases, 'application_connection', connect), patch.object(purchases, '_set_actor', return_value='00008701-0000-0000-0000-000000000001'):
            self.assertEqual(purchases.handle(event, None)['statusCode'], 201)
        self.assertEqual(calls[0][1]['operation'], 'administracion.documento.solicitud_compra.crear')

    def status_event(self, body, method='PATCH'):
        return self.event(method, 'ordenes/00008704-0000-0000-0000-000000000001/estado', body)

    def test_order_status_rejects_unknown_value_without_connecting(self):
        for body in ({'company_id': '00008703-0000-0000-0000-000000000001', 'estado': 'cancelada'},
                     {'company_id': '00008703-0000-0000-0000-000000000001', 'estado': 'enviada', 'version': 1},
                     {'company_id': '00008703-0000-0000-0000-000000000001'}):
            with patch.object(purchases, 'authenticated_identity', return_value=('issuer', 'subject')), patch.object(purchases, 'application_connection') as database:
                self.assertEqual(purchases.handle(self.status_event(body), None)['statusCode'], 400)
                database.assert_not_called()

    def test_order_status_only_accepts_patch(self):
        with patch.object(purchases, 'authenticated_identity', return_value=('issuer', 'subject')), patch.object(purchases, 'application_connection') as database:
            response = purchases.handle(self.status_event({'company_id': '00008703-0000-0000-0000-000000000001', 'estado': 'enviada'}, 'POST'), None)
            self.assertEqual(response['statusCode'], 404)
            database.assert_not_called()

    def test_order_status_calls_manual_status_command(self):
        calls = []
        class Connection:
            def run(self, sql, **values):
                calls.append((sql, values))
                if 'purchase_order_status_set' in sql:
                    return [[{'id': '00008704-0000-0000-0000-000000000001', 'estado': values['estado']}]]
                return [[None]]
        @contextmanager
        def connect(**kwargs):
            self.assertTrue(kwargs['write'])
            yield Connection()
        for estado in purchases.ORDER_STATUSES:
            calls.clear()
            event = self.status_event({'company_id': '00008703-0000-0000-0000-000000000001', 'estado': estado})
            with patch.object(purchases, 'authenticated_identity', return_value=('issuer', 'subject')), patch.object(purchases, 'application_connection', connect), patch.object(purchases, '_set_actor', return_value='00008701-0000-0000-0000-000000000001'):
                response = purchases.handle(event, None)
            self.assertEqual(response['statusCode'], 200)
            self.assertEqual(json.loads(response['body'])['data']['estado'], estado)
            self.assertEqual(calls[0][1]['operation'], 'administracion.documento.orden_compra.estado')
            self.assertEqual(calls[1][1], {'company': '00008703-0000-0000-0000-000000000001',
                                           'id': '00008704-0000-0000-0000-000000000001', 'estado': estado})

    def list_event(self, path, query):
        event = self.event('GET', path)
        event['queryStringParameters'] = {'company_id': '00008703-0000-0000-0000-000000000001', **query}
        return event

    def test_orders_list_filters_by_status(self):
        calls = []
        class Connection:
            def run(self, sql, **values):
                calls.append((sql, values))
                if 'purchase_order_list_by_status' in sql:
                    return [[[{'id': 'a'}, {'id': 'b'}, {'id': 'c'}]]]
                return [[None]]
        @contextmanager
        def connect(**kwargs):
            self.assertFalse(kwargs['write'])
            yield Connection()
        event = self.list_event('ordenes', {'estado': 'completada', 'limit': '2'})
        with patch.object(purchases, 'authenticated_identity', return_value=('issuer', 'subject')), patch.object(purchases, 'application_connection', connect), patch.object(purchases, '_set_actor', return_value='00008701-0000-0000-0000-000000000001'):
            response = purchases.handle(event, None)
        self.assertEqual(response['statusCode'], 200)
        data = json.loads(response['body'])['data']
        self.assertEqual([row['id'] for row in data['items']], ['a', 'b'])
        self.assertEqual(data['next_cursor'], 'b')
        self.assertEqual(calls[1][1], {'company': '00008703-0000-0000-0000-000000000001', 'estado': 'completada', 'limit': 3, 'after': None})

    def test_status_filter_is_only_valid_for_the_order_list(self):
        for path, query in (('ordenes', {'estado': 'cancelada'}), ('solicitudes', {'estado': 'completada'}),
                            ('facturas', {'estado': 'completada'}), ('opciones', {'estado': 'completada'}),
                            ('ordenes/00008704-0000-0000-0000-000000000001', {'estado': 'completada'})):
            with patch.object(purchases, 'authenticated_identity', return_value=('issuer', 'subject')), patch.object(purchases, 'application_connection') as database:
                self.assertEqual(purchases.handle(self.list_event(path, query), None)['statusCode'], 400, path)
                database.assert_not_called()


if __name__ == '__main__':
    unittest.main()
