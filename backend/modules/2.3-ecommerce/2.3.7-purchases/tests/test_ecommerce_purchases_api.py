"""Adapter contract tests; authorization is covered by the effective-role SQL test (Database 138)."""
from contextlib import contextmanager
import json
import unittest
from unittest.mock import patch
from ecommerce_purchases_api import handler as api

TENANT = '00013802-0000-0000-0000-000000000001'
COMPANY = '00013803-0000-0000-0000-000000000001'
ORDER = '00013805-0000-0000-0000-000000000001'
ACTOR = '00013801-0000-0000-0000-000000000002'


LINE = '00013906-0000-0000-0000-000000000001'
LINE2 = '00013906-0000-0000-0000-000000000002'


def event(method='GET', path='', query=None, body=None, tenant=TENANT, key=None):
    headers = {'X-MasterERP-Tenant-Id': tenant} if tenant else {}
    if key is not None:
        headers['Idempotency-Key'] = key
    return {'rawPath': '/v1/ecommerce/purchases/orders' + path, 'requestContext': {'http': {'method': method}},
            'headers': headers,
            'queryStringParameters': query if query is not None else ({'company_id': COMPANY} if method == 'GET' else None),
            'body': json.dumps(body) if body is not None else None}


class Connection:
    def __init__(self, result):
        self.calls, self.result = [], result

    def run(self, sql, **values):
        self.calls.append((sql, values))
        return [[self.result if sql.startswith('SELECT ecommerce.') else None]]


class EcommercePurchasesTest(unittest.TestCase):
    def call(self, request, result=None, identity=('issuer', 'subject')):
        connection = Connection(result)
        opened = []

        @contextmanager
        def connect(**kwargs):
            opened.append(kwargs)
            yield connection
        with patch.object(api, 'authenticated_identity', return_value=identity), \
                patch.object(api, 'application_connection', connect), patch.object(api, '_set_actor', return_value=ACTOR):
            response = api.handle(request, None)
        return response, json.loads(response['body']), connection.calls, opened

    def test_missing_auth_does_not_connect(self):
        with patch.object(api, 'authenticated_identity', side_effect=api.AccessError(401, 'access_token_required')), \
                patch.object(api, 'application_connection') as database:
            self.assertEqual(api.handle(event(), None)['statusCode'], 401)
            database.assert_not_called()

    def test_unknown_routes_and_methods_are_404_without_auth(self):
        for request in (event('POST'), event('DELETE', '/' + ORDER), event('GET', '/' + ORDER + '/estado'),
                        event('PATCH', '/' + ORDER), event('GET', '/not-a-uuid'), event('GET', '/' + ORDER + '/lineas'),
                        event('GET', '/' + ORDER + '/cost-review'), event('PATCH', '/' + ORDER + '/cost-review')):
            with patch.object(api, 'authenticated_identity') as auth:
                self.assertEqual(api.handle(request, None)['statusCode'], 404)
                auth.assert_not_called()

    def test_list_reads_completed_function_with_keyset_page(self):
        rows = [{'id': '00013805-0000-0000-0000-00000000000%d' % i, 'estado': 'completada'} for i in (1, 2, 3)]
        response, body, calls, opened = self.call(event(query={'company_id': COMPANY, 'limit': '2'}), rows)
        self.assertEqual(response['statusCode'], 200)
        self.assertEqual(opened, [{'write': False}])
        self.assertEqual(body['data']['items'], rows[:2])
        self.assertEqual(body['data']['next_cursor'], rows[1]['id'])
        self.assertIn('ecommerce.purchase_order_list', calls[-1][0])
        self.assertEqual(calls[-1][1], {'company': COMPANY, 'limit': 3, 'after': None})
        self.assertEqual(calls[0][1]['operation'], 'ecommerce.purchases.orders.read')
        self.assertEqual(calls[0][1]['tenant'], TENANT)

    def test_list_last_page_has_no_cursor(self):
        _, body, calls, _ = self.call(event(query={'company_id': COMPANY, 'after': ORDER}), [{'id': ORDER}])
        self.assertIsNone(body['data']['next_cursor'])
        self.assertEqual(calls[-1][1]['after'], ORDER)

    def test_list_rejects_bad_query_without_connecting(self):
        for query in ({'company_id': COMPANY, 'estado': 'borrador'}, {'company_id': COMPANY, 'limit': '0'},
                      {'company_id': COMPANY, 'limit': '101'}, {'company_id': 'x'}, {}, {'company_id': COMPANY, 'after': 'x'}):
            with patch.object(api, 'authenticated_identity', return_value=('i', 's')), patch.object(api, 'application_connection') as database:
                self.assertEqual(api.handle(event(query=query), None)['statusCode'], 400)
                database.assert_not_called()

    def test_missing_tenant_header_is_400(self):
        with patch.object(api, 'authenticated_identity', return_value=('i', 's')), patch.object(api, 'application_connection') as database:
            self.assertEqual(api.handle(event(tenant=None), None)['statusCode'], 400)
            database.assert_not_called()

    def test_detail_calls_read_function(self):
        order = {'id': ORDER, 'estado': 'completada', 'lineas': []}
        response, body, calls, opened = self.call(event('GET', '/' + ORDER), order)
        self.assertEqual(response['statusCode'], 200)
        self.assertEqual(body['data'], order)
        self.assertIn('ecommerce.purchase_order_read', calls[-1][0])
        self.assertEqual(calls[-1][1], {'company': COMPANY, 'id': ORDER})
        self.assertEqual(opened, [{'write': False}])

    def test_status_change_uses_write_transaction_operation_and_version(self):
        order = {'id': ORDER, 'estado': 'recepcion', 'estado_version': 3}
        response, body, calls, opened = self.call(
            event('PATCH', '/' + ORDER + '/estado', body={'company_id': COMPANY, 'estado': 'recepcion', 'estado_version': 2}), order)
        self.assertEqual(response['statusCode'], 200)
        self.assertEqual(body['data'], order)
        self.assertEqual(opened, [{'write': True}])
        self.assertEqual(calls[0][1]['operation'], 'ecommerce.purchases.orders.estado')
        self.assertIn('ecommerce.purchase_order_status_change', calls[-1][0])
        self.assertEqual(calls[-1][1], {'company': COMPANY, 'id': ORDER, 'estado': 'recepcion', 'version': 2})

    def test_status_change_without_version_passes_null(self):
        _, _, calls, _ = self.call(event('PATCH', '/' + ORDER + '/estado', body={'company_id': COMPANY, 'estado': 'transito'}), {'id': ORDER})
        self.assertIsNone(calls[-1][1]['version'])

    def test_status_change_rejects_bad_bodies_without_connecting(self):
        bodies = ({'company_id': COMPANY, 'estado': 'cancelada'}, {'company_id': COMPANY},
                  {'company_id': COMPANY, 'estado': 'transito', 'estado_version': True},
                  {'company_id': COMPANY, 'estado': 'transito', 'estado_version': -1},
                  {'company_id': COMPANY, 'estado': 'transito', 'extra': 1}, ['x'])
        for body in bodies:
            with patch.object(api, 'authenticated_identity', return_value=('i', 's')), patch.object(api, 'application_connection') as database:
                self.assertEqual(api.handle(event('PATCH', '/' + ORDER + '/estado', body=body), None)['statusCode'], 400, body)
                database.assert_not_called()

    def test_cost_review_uses_write_transaction_operation_and_key(self):
        decisions = [{'line_id': LINE, 'action': 'actualizar', 'expected_product_version': 3},
                     {'line_id': LINE2.upper(), 'action': 'dejar'}]
        order = {'id': ORDER, 'cost_review': {'pendientes': 0}}
        response, body, calls, opened = self.call(
            event('POST', '/' + ORDER + '/cost-review', body={'company_id': COMPANY, 'decisions': decisions}, key='cost-1'), order)
        self.assertEqual(response['statusCode'], 200)
        self.assertEqual(body['data'], order)
        self.assertEqual(opened, [{'write': True}])
        self.assertEqual(calls[0][1]['operation'], 'ecommerce.purchases.orders.cost_review')
        self.assertIn('ecommerce.purchase_order_cost_apply', calls[-1][0])
        self.assertIn('CAST(:decisions AS jsonb)', calls[-1][0])
        self.assertEqual(calls[-1][1]['company'], COMPANY)
        self.assertEqual(calls[-1][1]['id'], ORDER)
        self.assertEqual(calls[-1][1]['key'], 'cost-1')
        self.assertEqual(json.loads(calls[-1][1]['decisions']),
                         [{'line_id': LINE, 'action': 'actualizar', 'expected_product_version': 3},
                          {'line_id': LINE2, 'action': 'dejar'}])

    def test_cost_review_rejects_bad_requests_without_connecting(self):
        good = {'line_id': LINE, 'action': 'dejar'}
        cases = (
            ({'company_id': COMPANY, 'decisions': [good]}, None),
            ({'company_id': COMPANY, 'decisions': [good]}, 'bad key with spaces'),
            ({'company_id': COMPANY, 'decisions': [good]}, 'x' * 129),
            ({'company_id': COMPANY, 'decisions': []}, 'k'),
            ({'company_id': COMPANY, 'decisions': [good] * 2}, 'k'),
            ({'company_id': COMPANY, 'decisions': [dict(good, line_id='00013906-0000-0000-0000-%012d' % i) for i in range(201)]}, 'k'),
            ({'company_id': COMPANY, 'decisions': [{'line_id': LINE, 'action': 'actualizar'}]}, 'k'),
            ({'company_id': COMPANY, 'decisions': [{'line_id': LINE, 'action': 'actualizar', 'expected_product_version': True}]}, 'k'),
            ({'company_id': COMPANY, 'decisions': [{'line_id': LINE, 'action': 'actualizar', 'expected_product_version': 0}]}, 'k'),
            ({'company_id': COMPANY, 'decisions': [{'line_id': LINE, 'action': 'borrar'}]}, 'k'),
            ({'company_id': COMPANY, 'decisions': [{'line_id': 'x', 'action': 'dejar'}]}, 'k'),
            ({'company_id': COMPANY, 'decisions': [dict(good, extra=1)]}, 'k'),
            ({'company_id': COMPANY, 'decisions': [good], 'extra': 1}, 'k'),
            ({'decisions': [good]}, 'k'),
            ({'company_id': 'x', 'decisions': [good]}, 'k'),
            (['x'], 'k'),
        )
        for body, key in cases:
            with patch.object(api, 'authenticated_identity', return_value=('i', 's')), patch.object(api, 'application_connection') as database:
                self.assertEqual(api.handle(event('POST', '/' + ORDER + '/cost-review', body=body, key=key), None)['statusCode'], 400, (body, key))
                database.assert_not_called()

    def test_cost_review_rejects_query_string(self):
        request = event('POST', '/' + ORDER + '/cost-review', query={'company_id': COMPANY},
                        body={'company_id': COMPANY, 'decisions': [{'line_id': LINE, 'action': 'dejar'}]}, key='k')
        with patch.object(api, 'authenticated_identity', return_value=('i', 's')), patch.object(api, 'application_connection') as database:
            self.assertEqual(api.handle(request, None)['statusCode'], 400)
            database.assert_not_called()

    def test_sql_errors_map_to_fixed_codes_without_leaking(self):
        for state, status, code in (('42501', 403, 'access_denied'), ('P0002', 404, 'not_found'),
                                    ('40001', 409, 'stale_version'), ('22023', 400, 'invalid_request'), ('XX000', 503, 'service_unavailable'),
                                    ('55000', 409, 'order_not_completed'), ('23505', 409, 'idempotency_conflict')):
            @contextmanager
            def failing(**kwargs):
                raise Exception({'C': state, 'M': 'sensitive-row-must-not-escape'})
                yield
            with patch.object(api, 'authenticated_identity', return_value=('i', 's')), patch.object(api, 'application_connection', failing):
                response = api.handle(event('GET', '/' + ORDER), None)
            self.assertEqual(response['statusCode'], status)
            self.assertEqual(json.loads(response['body'])['error'], code)
            self.assertNotIn('sensitive', response['body'])


if __name__ == '__main__':
    unittest.main()
