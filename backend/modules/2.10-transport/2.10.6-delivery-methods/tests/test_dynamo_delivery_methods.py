import pathlib
import sys
from decimal import Decimal
from unittest import TestCase
from uuid import uuid4

from standard_serverless.admin import AdminContext
from standard_serverless.store import BoundStore, Mutation, Scope, StorageConflict
from delivery_methods_api.dynamo_repository import DynamoDeliveryMethodsRepository

BACKEND = next(p for p in pathlib.Path(__file__).resolve().parents if p.name == 'backend')
sys.path.insert(0, str(BACKEND / 'shared/standard-serverless/tests'))
from test_journal import JournalClient


class DeliveryMethodTests(TestCase):
    def setUp(self):
        self.tenant, self.company, self.actor, self.node, self.shop = [str(uuid4()) for _ in range(5)]
        self.scope = Scope(self.tenant, self.company, 2, str(uuid4()))
        self.client = JournalClient(self.scope)
        self.denied = set()
        self.storage().transact([
            Mutation('operaciones.nodos', {'id': self.node}, None, {'id': self.node}),
            Mutation('ventas_digitales.tiendas', {'id': self.shop}, None, {'id': self.shop})], 'fixture')

    def storage(self):
        return BoundStore(self.client, 'test-operations', self.scope, protocol='standard-journal-v1')

    def repo(self):
        return DynamoDeliveryMethodsRepository(AdminContext(self.storage(), self.actor, str(uuid4()),
            lambda a, t, c, cap, perm, node: perm not in self.denied), str.casefold, lambda c: 'EUR')

    def create(self, kind='PICKUP', key='delivery-create'):
        return self.repo().create(self.company, {'type': kind, 'name': 'Método ' + key,
            'configuration': {'node_ids': [self.node], 'pricing_rules': [{'kind': 'FIXED', 'currency': 'EUR',
                                                                    'base_fee': Decimal('1.25')}]}}, key)

    def test_create_replay_publish_archive_restore_and_exact_quote(self):
        created = self.create()
        self.assertEqual(self.create(), created)
        self.assertEqual(created['configuration']['node_ids'], [self.node])
        active = self.repo().update(self.company, created['id'], {'version': 1, 'active': True})
        self.assertTrue(active['active'])
        selection = [{'method_id': created['id'], 'node_id': self.node, 'default': True}]
        self.assertEqual(len(self.repo().save_store_methods(self.company, self.shop, selection)), 1)
        self.repo().archive(self.company, created['id'], {'version': 2, 'reason': 'Retirado temporalmente'})
        self.assertFalse(self.repo().store_methods(self.company, self.shop)[0]['enabled'])
        self.assertEqual(self.repo().list(self.company, None, None, 50), [])
        restored = self.repo().restore(self.company, created['id'], {'version': 3, 'reason': 'Restaurado'})
        self.assertFalse(restored['active'])
        self.assertFalse(self.repo().store_methods(self.company, self.shop)[0]['enabled'])
        quote = self.repo().preview_quote({'kind': 'FIXED', 'currency': 'EUR', 'base_fee': Decimal('1.25')}, 10, 0)
        self.assertEqual(quote['fee'], Decimal('1.25'))

    def test_external_requires_attested_connection_before_activation_or_publication(self):
        external = self.create('EXTERNAL_CARRIER')
        with self.assertRaises(StorageConflict):
            self.repo().update(self.company, external['id'], {'version': 1, 'active': True})
        scope = {'tenant_id': self.tenant, 'empresa_id': self.company}
        key = {**scope, 'capability': 'SHIPPING', 'provider_code': 'CARRIER'}
        self.storage().transact([Mutation('integraciones.proveedor_conexiones', key, None,
            {**key, 'status': 'CONNECTED', 'connection_ref': 'nexus-carrier-fixture', 'source_version': 1})], 'attestation')
        self.repo().bind_provider(self.company, external['id'], {'version': 1, 'provider_code': 'CARRIER',
                                                              'connection_ref': 'nexus-carrier-fixture'})
        self.assertTrue(self.repo().update(self.company, external['id'], {'version': 2, 'active': True})['active'])
        before = self.storage().get('integraciones.proveedor_conexiones', key)
        self.storage().transact([Mutation('integraciones.proveedor_conexiones', key, before,
                                        {**before, 'status': 'DISCONNECTED'})], 'disconnect')
        with self.assertRaises(StorageConflict):
            self.repo().save_store_methods(self.company, self.shop, [{'method_id': external['id'], 'node_id': self.node}])

    def test_scope_stale_version_and_denied_publication(self):
        created = self.create()
        with self.assertRaises(PermissionError):
            self.repo().get(str(uuid4()), created['id'])
        with self.assertRaises(StorageConflict):
            self.repo().update(self.company, created['id'], {'version': 0, 'active': True})
        self.denied.add('digital_sales.ecommerce.write')
        with self.assertRaises(PermissionError):
            self.repo().save_store_methods(self.company, self.shop, [])
