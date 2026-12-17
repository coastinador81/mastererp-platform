import copy
from decimal import Decimal
from types import SimpleNamespace
from unittest import TestCase
from uuid import uuid4

from standard_serverless import StorageConflict
from nexus_api.dynamo_stripe_checkout import DynamoStripeCheckoutAuthority
from tenant_security.http import HttpError


TENANT, COMPANY, STORE, CUSTOMER, ACTOR, ORDER, CONNECTION = [str(uuid4()) for _ in range(7)]


class Memory:
    scope = SimpleNamespace(tenant_id=TENANT, company_id=COMPANY)

    def __init__(self):
        scope = {'tenant_id': TENANT, 'empresa_id': COMPANY}
        self.fail, self.commits = False, []
        self.rows = {
            'ventas_digitales.cliente_identidades': [{**scope, 'cliente_id': CUSTOMER, 'user_id': ACTOR}],
            'ventas_digitales.tiendas': [{**scope, 'id': STORE, 'dominio': 'salascorreia.pt', 'estado': 'ACTIVE',
                'configuracion': {'paymentProviders': {'stripe': {'enabled': True, 'methods': {'card': True, 'link': False}}}}}],
            'operaciones.pedidos': [{**scope, 'id': ORDER, 'cliente_id': CUSTOMER, 'creado_por': ACTOR,
                'numero': 'ORD-TEST', 'estado': 'PENDING', 'version': 1, 'moneda': 'EUR', 'total': Decimal('2.94'),
                'pago_snapshot': {'method': 'stripe', 'status': 'PENDING_PAYMENT'}}],
            'organizacion.companies': [{'id': COMPANY, 'tenant_id': TENANT, 'country_code': 'PT'}],
            'integraciones.proveedor_onboardings': [{**scope, 'id': CONNECTION, 'provider_code': 'STRIPE',
                'provider_account_ref': 'acct_test_merchant', 'status': 'CONNECTED', 'charges_enabled': True,
                'created_at': '2026-12-16T00:00:00.12345Z', 'environment': 'test', 'payment_methods': [
                    {'code': 'card', 'label': 'Card', 'settlement': 'synchronous'},
                    {'code': 'link', 'label': 'Link', 'settlement': 'synchronous'}]}]}

    def get(self, table, key):
        return next((copy.deepcopy(row) for row in self.rows.get(table, []) if all(row.get(k) == v for k, v in key.items())), None)

    def query(self, table):
        return copy.deepcopy(self.rows.get(table, []))

    def transact(self, changes, token):
        if self.fail:
            raise StorageConflict('Injected transaction conflict')
        keys = [(row.table, tuple(sorted(row.key.items()))) for row in changes]
        if len(set(keys)) != len(keys):
            raise AssertionError('Duplicate transaction target')
        for change in changes:
            if self.get(change.table, change.key) != change.before:
                raise StorageConflict('Concurrent write')
        for change in changes:
            rows = self.rows.setdefault(change.table, [])
            rows[:] = [row for row in rows if not all(row.get(k) == v for k, v in change.key.items())]
            if change.after is not None:
                rows.append(copy.deepcopy(change.after))
        self.commits.append(changes)


class StripeDynamoTests(TestCase):
    def setUp(self):
        self.store, self.actor = Memory(), ACTOR
        self.authority = DynamoStripeCheckoutAuthority(self.store, lambda claims, tenant, company: self.actor,
                                                      'test', str(uuid4()))

    def start(self, key='checkout-1'):
        return self.authority.checkout_start({}, 'salascorreia.pt', ORDER, key)

    def attached(self):
        payment = self.start()
        self.authority.checkout_attach({}, payment['attempt_id'], 'cs_test_fixture')
        return payment

    def event(self, *, status='paid', event_type='checkout.session.completed', identifier='evt_fixture_1', created='2026-12-16T12:00:00Z'):
        return {'event_id': identifier, 'event_type': event_type, 'created_at': created,
                'livemode': False, 'account_ref': 'acct_test_merchant', 'session_id': 'cs_test_fixture',
                'payment_status': status, 'amount_total': 294, 'currency': 'eur'}

    def test_start_uses_server_amount_methods_identity_and_idempotency(self):
        payment = self.start()
        self.assertEqual(payment['amount_minor'], 294)
        self.assertEqual(payment['payment_methods'], ['card'])
        self.assertEqual(payment['country_code'], 'PT')
        self.assertEqual(self.start(), payment)
        self.assertEqual(len(self.store.commits), 1)
        with self.assertRaises(StorageConflict):
            self.start('another-key')
        self.assertEqual(len(self.store.rows['integraciones.proveedor_pago_intentos']), 1)

    def test_foreign_customer_and_live_reinterpretation_of_snapshot_are_denied(self):
        self.actor = str(uuid4())
        with self.assertRaises(PermissionError):
            self.start()
        self.actor = ACTOR
        self.authority.environment = 'live'
        self.store.rows['integraciones.proveedor_onboardings'][0].pop('environment')
        with self.assertRaises(StorageConflict):
            self.start()
        self.assertFalse(self.store.commits)

    def test_live_connection_cannot_reinterpret_legacy_test_order(self):
        self.authority.environment = 'live'
        self.store.rows['integraciones.proveedor_onboardings'][0]['environment'] = 'live'
        with self.assertRaises(StorageConflict):
            self.start()
        self.assertFalse(self.store.commits)
        self.store.rows['operaciones.pedidos'][0]['pago_snapshot']['environment'] = 'live'
        self.start()
        self.assertEqual(len(self.store.commits), 1)

    def test_attach_cannot_replace_session_or_mix_environments(self):
        payment = self.attached()
        with self.assertRaises(StorageConflict):
            self.authority.checkout_attach({}, payment['attempt_id'], 'cs_test_other')
        with self.assertRaises(StorageConflict):
            self.authority.checkout_attach({}, payment['attempt_id'], 'cs_live_fixture')
        self.assertEqual(self.authority.checkout_status({}, ORDER)['payment_status'], 'SESSION_READY')

    def test_paid_event_confirms_order_attempt_ledger_history_and_audit_together(self):
        self.attached()
        event = self.event()
        result = self.authority.checkout_webhook(event)
        self.assertEqual(result['status'], 'PAID')
        self.assertEqual(self.store.rows['operaciones.pedidos'][0]['estado'], 'CONFIRMED')
        tables = {change.table for change in self.store.commits[-1]}
        self.assertTrue({'integraciones.proveedor_pago_eventos', 'integraciones.proveedor_pago_intentos',
                         'operaciones.pedidos', 'operaciones.pedido_eventos', 'auditoria.events'} <= tables)
        count = len(self.store.commits)
        self.assertTrue(self.authority.checkout_webhook(event)['duplicate'])
        self.assertEqual(count, len(self.store.commits))
        self.assertEqual(self.authority.checkout_status({}, ORDER)['payment_status'], 'PAID')

    def test_wrong_account_amount_currency_or_mode_do_not_change_anything(self):
        self.attached()
        before = copy.deepcopy(self.store.rows)
        for field, value in [('account_ref', 'acct_other'), ('amount_total', 295), ('currency', 'usd'),
                             ('livemode', True), ('session_id', None)]:
            with self.subTest(field=field), self.assertRaises((HttpError, StorageConflict)):
                self.authority.checkout_webhook({**self.event(), field: value})
        self.assertEqual(before, self.store.rows)

    def test_late_failure_never_reverses_a_paid_order(self):
        self.attached()
        self.authority.checkout_webhook(self.event())
        result = self.authority.checkout_webhook(self.event(status='unpaid', event_type='checkout.session.async_payment_failed', identifier='evt_late_failure'))
        self.assertTrue(result['ignored'])
        self.assertEqual(self.store.rows['operaciones.pedidos'][0]['pago_snapshot']['status'], 'PAID')
        self.assertEqual(len(self.store.rows['operaciones.pedido_eventos']), 1)

    def test_asynchronous_processing_failure_and_success_are_ordered(self):
        self.attached()
        self.authority.checkout_webhook(self.event(status='unpaid'))
        self.assertEqual(self.store.rows['operaciones.pedidos'][0]['estado'], 'PENDING')
        self.assertEqual(self.authority.checkout_status({}, ORDER)['payment_status'], 'PROCESSING')
        self.authority.checkout_webhook(self.event(status='unpaid', event_type='checkout.session.async_payment_failed',
            identifier='evt_failure', created='2026-12-16T12:01:00Z'))
        result = self.authority.checkout_webhook(self.event(status='unpaid', identifier='evt_older_processing'))
        self.assertTrue(result['ignored'])
        self.authority.checkout_webhook(self.event(event_type='checkout.session.async_payment_succeeded',
            identifier='evt_success', created='2026-12-16T12:02:00Z'))
        self.assertEqual(self.store.rows['operaciones.pedidos'][0]['estado'], 'CONFIRMED')
        self.assertNotIn('failed_at', self.store.rows['operaciones.pedidos'][0]['pago_snapshot'])

    def test_webhook_conflict_does_not_confirm_order_without_attempt_or_ledger(self):
        self.attached()
        before = copy.deepcopy(self.store.rows)
        self.store.fail = True
        with self.assertRaises(StorageConflict):
            self.authority.checkout_webhook(self.event())
        self.assertEqual(before, self.store.rows)
