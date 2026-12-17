import copy
from types import SimpleNamespace
from unittest import TestCase
from uuid import uuid4

from standard_serverless import StorageConflict
from standard_serverless.admin import AdminContext
from tenant_security.http import HttpError
from orders_api.dynamo_confirmation import OrderConfirmationService


TENANT, COMPANY, ACTOR, BRANCH, ORDER = [str(uuid4()) for _ in range(5)]


class Memory:
    scope = SimpleNamespace(tenant_id=TENANT, company_id=COMPANY)

    def __init__(self):
        self.commits = []
        self.fail = False
        self.rows = {'operaciones.pedidos': [
            {'id': ORDER, 'tenant_id': TENANT, 'empresa_id': COMPANY, 'sucursal_id': BRANCH,
             'estado': 'PENDING', 'version': 1, 'pago_snapshot': {'method': 'custom', 'status': 'PENDING_VERIFICATION'}}]}

    def get(self, table, key):
        return next((copy.deepcopy(row) for row in self.rows.get(table, [])
                     if all(row.get(k) == v for k, v in key.items())), None)

    def query(self, table):
        return copy.deepcopy(self.rows.get(table, []))

    def transact(self, changes, token):
        if self.fail:
            raise StorageConflict('Injected conflict')
        for change in changes:
            if self.get(change.table, change.key) != change.before:
                raise StorageConflict('Concurrent change')
        for change in changes:
            rows = self.rows.setdefault(change.table, [])
            rows[:] = [row for row in rows if not all(row.get(k) == v for k, v in change.key.items())]
            if change.after is not None:
                rows.append(copy.deepcopy(change.after))
        self.commits.append(changes)


class ConfirmationTests(TestCase):
    def setUp(self):
        self.store, self.finance, self.denied = Memory(), False, set()
        self.context = AdminContext(self.store, ACTOR, str(uuid4()), lambda actor, tenant, company, module, permission, node: permission not in self.denied)
        self.service = OrderConfirmationService(self.context, lambda tenant, company: self.finance)
        self.payload = {'version': 1, 'status': 'CONFIRMED', 'reason': 'PAYMENT_VALIDATED',
                        'detail': 'Receipt checked by store', 'payment_review': True}

    def confirm(self, key='review-1'):
        return self.service.confirm(COMPANY, ORDER, self.payload, key)

    def test_all_manual_methods_review_and_confirm_in_one_transaction(self):
        for method in ('mobile', 'transfer', 'mobile_payment', 'bank_transfer', 'custom'):
            with self.subTest(method=method):
                self.setUp()
                self.store.rows['operaciones.pedidos'][0]['pago_snapshot']['method'] = method
                result = self.confirm()
                self.assertEqual(result['estado'], 'CONFIRMED')
                self.assertEqual(result['pago_snapshot']['status'], 'VALIDATED')
                self.assertEqual(result['pago_snapshot']['review_owner'], 'ecommerce')
                self.assertEqual(len(self.store.commits), 1)
                self.assertEqual(len(self.store.rows['administracion.revisiones_pago']), 1)
                self.assertNotIn('administracion.documentos', self.store.rows)
                self.assertEqual(self.confirm(), result)
                self.assertEqual(len(self.store.commits), 1)

    def test_finance_subscription_and_unverified_subscription_block_this_flow(self):
        for value in (True, None, 'false'):
            self.finance = value
            with self.assertRaises(HttpError):
                self.confirm()
        self.assertFalse(self.store.commits)

    def test_provider_payments_cannot_be_manually_validated(self):
        for method in ('stripe', 'paypal', 'cash'):
            self.store.rows['operaciones.pedidos'][0]['pago_snapshot']['method'] = method
            with self.assertRaises(StorageConflict):
                self.confirm()
        self.assertFalse(self.store.commits)

    def test_review_permission_is_required_in_addition_to_order_write(self):
        self.denied.add('digital_sales.ecommerce.payments.review')
        with self.assertRaises(PermissionError):
            self.confirm()
        self.assertFalse(self.store.commits)

    def test_stale_version_and_cross_company_never_write(self):
        self.payload['version'] = 2
        with self.assertRaises(StorageConflict):
            self.confirm()
        with self.assertRaises(PermissionError):
            self.service.confirm(ACTOR, ORDER, self.payload, 'wrong-company')
        self.assertFalse(self.store.commits)

    def test_failed_transaction_keeps_payment_order_review_and_idempotency_unchanged(self):
        before = copy.deepcopy(self.store.rows)
        self.store.fail = True
        with self.assertRaises(StorageConflict):
            self.confirm()
        self.assertEqual(self.store.rows, before)

    def test_cash_confirmation_keeps_collection_pending(self):
        self.store.rows['operaciones.pedidos'][0]['pago_snapshot'] = {'method': 'cash', 'status': 'PENDING_COLLECTION'}
        self.payload.update(payment_review=False, reason='ORDER_ACCEPTED', detail=None)
        result = self.confirm('cash-confirm')
        self.assertEqual(result['pago_snapshot']['status'], 'PENDING_COLLECTION')
        self.assertEqual(result['estado'], 'CONFIRMED')
        self.assertNotIn('administracion.revisiones_pago', self.store.rows)

    def test_changed_evidence_cannot_reuse_key(self):
        self.confirm()
        self.payload['detail'] = 'Other evidence'
        with self.assertRaises(StorageConflict):
            self.confirm()
        self.assertEqual(len(self.store.commits), 1)
