import copy
from decimal import Decimal
from unittest import TestCase
from uuid import uuid4
import json

from standard_serverless import StorageConflict
from standard_serverless.admin import AdminContext
from tenant_security.http import HttpError
from orders_api.dynamo_read import DynamoOrderReadRepository
from test_dynamo_confirmation import Memory, TENANT, COMPANY, ORDER, ACTOR, BRANCH


class OrderReadTests(TestCase):
    def test_delivery_attempts_preserve_route_driver_and_failure_evidence(self):
        route, driver = str(uuid4()), str(uuid4())
        self.store.rows['operaciones.rutas'] = [{'id': route, 'fecha': '2026-12-16', 'repartidor_id': driver}]
        self.store.rows['transporte.repartidores'] = [{'id': driver, 'nombre': 'Driver'}]
        self.store.rows['operaciones.ruta_paradas'] = [
            {'ruta_id': route, 'pedido_id': ORDER, 'secuencia': 2, 'estado': 'FAILED',
             'evidencia': {'reason': 'Customer unavailable'}, 'actualizado_en': '2026-12-16T12:00:00Z'},
            {'ruta_id': route, 'pedido_id': str(uuid4()), 'secuencia': 1, 'estado': 'DELIVERED',
             'evidencia': {}, 'actualizado_en': '2026-12-16T11:00:00Z'}]
        attempts = self.repo.get(COMPANY, ORDER)['delivery_attempts']
        self.assertEqual(len(attempts), 1)
        self.assertEqual(attempts[0]['driver_name'], 'Driver')
        self.assertEqual(attempts[0]['evidence'], {'reason': 'Customer unavailable'})
        self.store.rows['transporte.repartidores'] = []
        self.assertIsNone(self.repo.get(COMPANY, ORDER)['delivery_attempts'][0]['driver_id'])

    def setUp(self):
        self.store, self.denied, self.finance = Memory(), set(), False
        self.context = AdminContext(self.store, ACTOR, str(uuid4()),
            lambda actor, tenant, company, module, permission, node: (permission, node) not in self.denied)
        self.names_calls = []
        def names(tenant, identifiers):
            self.names_calls.append((tenant, identifiers))
            return {identifier: 'Canonical user' for identifier in identifiers}
        self.repo = DynamoOrderReadRepository(self.context, names, lambda tenant, company: self.finance)
        order = self.store.rows['operaciones.pedidos'][0]
        order.update(numero='ORD-TEST', cliente_id=str(uuid4()), moneda='EUR', subtotal=Decimal('1.25'),
            tarifa_entrega=Decimal('0'), total=Decimal('1.25'), creado_en='2026-06-15T23:30:00+00:00',
            actualizado_en='2026-06-15T23:30:00+00:00', cliente_snapshot={'name': 'Customer', 'email': 'customer@example.test'},
            entrega_snapshot={}, ventana_entrega_ref='immediate', metodo_entrega='realtime')
        self.store.rows['organizacion.companies'] = [{'id': COMPANY, 'timezone': 'Europe/Lisbon'}]
        self.store.rows['organizacion.branches'] = [{'id': BRANCH, 'name': 'Main store'}]
        self.store.rows['operaciones.pedido_lineas'] = [{'id': str(uuid4()), 'pedido_id': ORDER, 'posicion': 1,
            'producto_id': str(uuid4()), 'producto_nombre': 'Product', 'cantidad': Decimal('1.25'),
            'precio_unitario': Decimal('1'), 'subtotal': Decimal('1.25')}]
        self.store.rows['operaciones.pedido_eventos'] = [{'id': str(uuid4()), 'pedido_id': ORDER,
            'estado_anterior': None, 'estado_nuevo': 'PENDING', 'motivo': 'STOREFRONT_CHECKOUT', 'detalle': None,
            'actor_id': ACTOR, 'creado_en': order['creado_en']}]

    def test_detail_uses_real_history_control_plane_names_and_payment_permissions(self):
        result = self.repo.get(COMPANY, ORDER)
        self.assertEqual(result['number'], 'ORD-TEST')
        self.assertEqual(result['items'][0]['quantity'], Decimal('1.25'))
        self.assertEqual(result['history'][0]['actor_name'], 'Canonical user')
        self.assertEqual(result['payment_review'], {'finance_required': False, 'can_review_in_ecommerce': True})
        self.assertEqual(self.names_calls[0], (TENANT, [ACTOR]))
        self.denied.add(('digital_sales.ecommerce.payments.review', BRANCH))
        self.assertFalse(self.repo.get(COMPANY, ORDER)['payment_review']['can_review_in_ecommerce'])

    def test_finance_subscription_is_authoritative_and_unknown_state_fails(self):
        self.finance = True
        self.assertEqual(self.repo.get(COMPANY, ORDER)['payment_review'],
                         {'finance_required': True, 'can_review_in_ecommerce': False})
        self.finance = None
        with self.assertRaises(HttpError):
            self.repo.get(COMPANY, ORDER)

    def test_local_company_date_uses_lisbon_summer_offset(self):
        self.assertEqual(len(self.repo.list(COMPANY, {'date_from': '2026-06-16', 'date_to': '2026-06-16'}, 25)['items']), 1)
        self.assertEqual(self.repo.list(COMPANY, {'date_to': '2026-06-15'}, 25)['items'], [])

    def test_cursor_pages_same_timestamp_without_duplicates_in_both_directions(self):
        base = self.store.rows['operaciones.pedidos'][0]
        identifiers = [str(uuid4()) for _ in range(4)]
        self.store.rows['operaciones.pedidos'] = [{**base, 'id': identifier} for identifier in identifiers]
        for ascending in (False, True):
            filters, found = {'ascending': ascending}, []
            for _ in range(3):
                page = self.repo.list(COMPANY, filters, 2)
                found.extend(row['id'] for row in page['items'])
                if page['next_cursor'] is None:
                    break
                filters.update(page['next_cursor'])
            self.assertEqual(found, sorted(identifiers, reverse=not ascending))

    def test_search_payment_and_node_filters_are_applied_before_pagination(self):
        page = self.repo.list(COMPANY, {'query': ' CUSTOMER@EXAMPLE.TEST ', 'payment': 'custom', 'node_id': BRANCH}, 1)
        self.assertEqual([row['id'] for row in page['items']], [ORDER])
        self.assertEqual(page['items'][0]['node_name'], 'Main store')
        self.assertEqual(self.repo.list(COMPANY, {'payment': 'cash'}, 1)['items'], [])

    def test_unauthorized_nodes_are_excluded_and_direct_access_is_denied(self):
        self.denied.add(('operations.orders.read', BRANCH))
        self.assertEqual(self.repo.list(COMPANY, {}, 25)['items'], [])
        with self.assertRaises(PermissionError):
            self.repo.get(COMPANY, ORDER)
        with self.assertRaises(PermissionError):
            self.repo.list(ACTOR, {}, 25)

    def test_note_idempotency_audit_and_control_plane_name(self):
        first = self.repo.add_note(COMPANY, ORDER, '  Prepare carefully  ', 'note-key')
        self.assertEqual(first['note'], 'Prepare carefully')
        self.assertEqual(first['actor_name'], 'Canonical user')
        self.assertEqual(first, self.repo.add_note(COMPANY, ORDER, 'Prepare carefully', 'note-key'))
        self.assertEqual(len(self.store.commits), 1)
        self.assertEqual(self.repo.notes(COMPANY, ORDER), [first])
        tables = {change.table for change in self.store.commits[0]}
        self.assertTrue({'operaciones.pedido_notas', 'auditoria.events', 'plataforma.idempotency_keys'} <= tables)
        with self.assertRaises(StorageConflict):
            self.repo.add_note(COMPANY, ORDER, 'Another note', 'note-key')

    def test_failed_note_transaction_and_unavailable_identity_do_not_write(self):
        before = copy.deepcopy(self.store.rows)
        self.store.fail = True
        with self.assertRaises(StorageConflict):
            self.repo.add_note(COMPANY, ORDER, 'Prepare carefully', 'note-key')
        self.assertEqual(before, self.store.rows)
        self.store.fail = False
        self.repo.identity_names = lambda tenant, identifiers: {}
        with self.assertRaises(HttpError):
            self.repo.add_note(COMPANY, ORDER, 'Prepare carefully', 'note-key')
        self.assertEqual(before, self.store.rows)

    def test_invalid_dates_cursor_and_limits_are_rejected(self):
        for filters, limit in [({'after': '2026-06-15T00:00:00Z'}, 25), ({'date_from': 'bad'}, 25),
                ({'date_from': '2026-12-17', 'date_to': '2026-12-16'}, 25), ({'status': 'ANY'}, 25),
                ({}, 0), ({'ascending': 'false'}, 25)]:
            with self.assertRaises(HttpError):
                self.repo.list(COMPANY, filters, limit)

    def test_existing_http_dispatch_can_use_read_model_and_exact_numeric_response(self):
        from orders_api.handler import _request
        from standard_serverless.http import standard_response
        event = {'requestContext': {'http': {'method': 'GET', 'path': '/v1/companies/c/orders/o'}},
                 'pathParameters': {'company_id': COMPANY, 'order_id': ORDER}}
        status, result = _request(event, self.repo)
        response = standard_response(status, result)
        parsed = json.loads(response['body'], parse_float=Decimal)
        self.assertEqual(response['statusCode'], 200)
        self.assertEqual(parsed['subtotal'], Decimal('1.25'))
        self.assertNotIsInstance(parsed['subtotal'], str)
        self.assertEqual(parsed['version'], 1)

    def test_sanitized_error_mapping_preserves_conflict_denial_and_unavailable(self):
        from standard_serverless.http import standard_error
        from standard_serverless import StorageNotActive
        for error, expected in [(StorageConflict('private details'), 409), (PermissionError('private details'), 403),
                (StorageNotActive('private details'), 503), (RuntimeError('private details'), 500)]:
            response = standard_error(error, 'request-correlation')
            self.assertEqual(response['statusCode'], expected)
            self.assertNotIn('private details', response['body'])

    def test_postgresql_fractional_timestamp_lengths_preserve_the_same_instant(self):
        from orders_api.dynamo_read import instant
        self.assertEqual(instant('2026-12-15T00:49:01.18228+00:00'), instant('2026-12-15T00:49:01.182280+00:00'))
        self.assertEqual(instant('2026-06-16T00:30:00.1+01:00'), instant('2026-06-15T23:30:00.100000Z'))
