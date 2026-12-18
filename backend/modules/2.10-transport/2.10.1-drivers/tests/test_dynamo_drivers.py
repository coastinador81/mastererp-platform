import pathlib
import sys
from unittest import TestCase
from uuid import uuid4

from standard_serverless.admin import AdminContext
from standard_serverless.store import BoundStore, Mutation, Scope, StorageConflict
from drivers_api.dynamo_repository import DynamoDriversRepository

BACKEND = next(p for p in pathlib.Path(__file__).resolve().parents if p.name == 'backend')
sys.path.insert(0, str(BACKEND / 'shared/standard-serverless/tests'))
from test_journal import JournalClient


class DriverTests(TestCase):
    def setUp(self):
        self.tenant, self.company, self.actor, self.node, self.user = [str(uuid4()) for _ in range(5)]
        self.scope = Scope(self.tenant, self.company, 3, str(uuid4()))
        self.client = JournalClient(self.scope)
        self.denied = set()
        self.storage().transact([Mutation('operaciones.nodos', {'id': self.node}, None, {'id': self.node})], 'node')

    def storage(self):
        return BoundStore(self.client, 'test-operations', self.scope, protocol='standard-journal-v1')

    def repo(self):
        return DynamoDriversRepository(AdminContext(self.storage(), self.actor, str(uuid4()),
            lambda a, t, c, cap, perm, node: perm not in self.denied), str.casefold,
            lambda user: user == self.user)

    def create(self, key='driver-create'):
        return self.repo().create(self.company, {'name': 'Andrea', 'phone': '+351912345678',
                                                'email': 'driver@example.test'}, key)

    def test_create_replay_update_identity_and_node_assignment(self):
        created = self.create()
        self.assertEqual(self.create(), created)
        updated = self.repo().update(self.company, created['id'], {'version': 1, 'user_id': self.user,
            'access_status': 'LINKED', 'availability': 'AVAILABLE'})
        self.assertEqual(updated['version'], 2)
        result = self.repo().assign(self.company, self.node, created['id'], True)
        self.assertEqual(result['node_ids'], [self.node])
        self.assertEqual(len(self.repo().list(self.company, self.node, 'ACTIVE', 50)), 1)
        with self.assertRaises(StorageConflict):
            self.repo().update(self.company, created['id'], {'version': 1, 'name': 'Stale'})

    def test_scope_permission_foreign_identity_and_unique_reference(self):
        created = self.create()
        with self.assertRaises(PermissionError):
            self.repo().get(str(uuid4()), created['id'])
        with self.assertRaises(PermissionError):
            self.repo().update(self.company, created['id'], {'version': 1, 'user_id': str(uuid4())})
        with self.assertRaises(StorageConflict):
            self.create('duplicate-email')
        self.denied.add('transport.drivers.write')
        with self.assertRaises(PermissionError):
            self.repo().update(self.company, created['id'], {'version': 1, 'name': 'Denied'})
        self.assertEqual(self.repo().get(self.company, created['id'])['version'], 1)
