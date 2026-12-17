from copy import deepcopy
from types import SimpleNamespace
from unittest import TestCase
from uuid import uuid4
from categories_api.dynamo_repository import DynamoCategoriesRepository
from standard_serverless.admin import AdminContext
from standard_serverless.store import StorageConflict


class Memory:
    def __init__(self):
        self.scope = SimpleNamespace(tenant_id=str(uuid4()), company_id=str(uuid4()))
        self.rows = {}

    def get(self, table, key):
        return next((deepcopy(row) for row in self.rows.get(table, [])
                     if all(row.get(field) == value for field,value in key.items())), None)

    def query(self, table):
        return deepcopy(self.rows.get(table, []))

    def transact(self, changes, token):
        for change in changes:
            if self.get(change.table, change.key) != change.before:
                raise StorageConflict('Concurrent change')
        for change in changes:
            rows = self.rows.setdefault(change.table, [])
            rows[:] = [row for row in rows if not all(row.get(k)==v for k,v in change.key.items())]
            if change.after is not None:
                rows.append(deepcopy(change.after))


class CategoriesTests(TestCase):
    def test_tree_replay_cycles_versions_and_permissions(self):
        storage = Memory()
        allowed = [True]
        context = AdminContext(storage, str(uuid4()), str(uuid4()), lambda *_: allowed[0])
        repo = DynamoCategoriesRepository(context, str.casefold)
        parent = repo.create({'slug':'food','name':'Food'}, 'parent')
        self.assertEqual(repo.create({'slug':'food','name':'Food'}, 'parent'), parent)
        repo.create({'slug':'snacks','name':'Snacks','parent_slug':'food'}, 'child')
        with self.assertRaises(StorageConflict):
            repo.update('food', {'version':1,'parent_slug':'snacks'})
        self.assertIsNone(repo.get('food')['parent_slug'])
        repo.update('snacks', {'version':1,'name':'New snacks'})
        with self.assertRaises(StorageConflict):
            repo.update('snacks', {'version':1,'name':'Stale'})
        self.assertEqual(repo.list(None,'sna%',5,0)['total'],1)
        self.assertEqual(len(storage.query('catalogo.categorias')),2)
        allowed[0] = False
        with self.assertRaises(PermissionError):
            repo.update('food', {'version':1,'name':'Denied'})
