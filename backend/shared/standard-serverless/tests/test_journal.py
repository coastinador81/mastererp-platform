import copy
from decimal import Decimal
from unittest import TestCase
from uuid import uuid4

from botocore.exceptions import ClientError
from standard_serverless.store import BoundStore, Mutation, Scope, StorageConflict, StorageNotActive, wire


class JournalClient:
    """Small conditional-write model; AWS expression acceptance needs DDB Local too."""
    def __init__(self, scope):
        self.scope, self.rows, self.calls = scope, {}, []
        self.hook = None
        self.rows['RUNTIME#STATE'] = {'PK': {'S': scope.partition}, 'SK': {'S': 'RUNTIME#STATE'},
            'status': {'S': 'ACTIVE'}, 'binding_version': {'N': str(scope.binding_version)},
            'resource_set_id': {'S': scope.resource_set_id}, 'storage_protocol': {'S': 'standard-journal-v1'}}

    def get_item(self, **request):
        item = self.rows.get(request['Key']['SK']['S'])
        return {'Item': copy.deepcopy(item)} if item else {}

    def query(self, **request):
        prefix = request['ExpressionAttributeValues'][':prefix']['S']
        return {'Items': [copy.deepcopy(self.rows[k]) for k in sorted(self.rows) if k.startswith(prefix)]}

    def transact_write_items(self, **request):
        writes = request['TransactItems']
        self.calls.append(copy.deepcopy(writes))
        if self.hook:
            self.hook(writes)
        runtime = self.rows['RUNTIME#STATE']
        guard = writes[0].get('Update') or writes[0]['ConditionCheck']
        values = guard['ExpressionAttributeValues']
        valid = (runtime['status'] == values[':active']
                 and runtime['binding_version'] == values[':version']
                 and runtime['storage_protocol'] == values[':protocol']
                 and runtime.get('journal_revision', {'N': '0'}) == values[':head']
                 and runtime['resource_set_id'] == values[':resource'])
        for operation in writes[1:]:
            item = operation['Put']['Item']
            prior = self.rows.get(item['SK']['S'])
            if prior and (item['SK']['S'].startswith('JOURNAL#COMMIT#')
                          or item['SK']['S'].startswith('JOURNAL#TOKEN#') or prior != item):
                valid = False
        if not valid:
            raise ClientError({'Error': {'Code': 'TransactionCanceledException'}}, 'TransactWriteItems')
        if 'Update' in writes[0]:
            runtime['journal_revision'] = copy.deepcopy(values[':next'])
        for operation in writes[1:]:
            item = operation['Put']['Item']
            self.rows[item['SK']['S']] = copy.deepcopy(item)


class JournalTests(TestCase):
    def setUp(self):
        self.scope = Scope(str(uuid4()), str(uuid4()), 2, str(uuid4()))
        self.client = JournalClient(self.scope)
        self.store = self.open()

    def open(self):
        return BoundStore(self.client, 'test-operations', self.scope, protocol='standard-journal-v1')

    def changes(self, count=180):
        return [Mutation('operaciones.items', {'id': str(i)}, None,
                         {'id': str(i), 'amount': Decimal('1.25'), 'label': 'x' * 3000})
                for i in range(count)]

    def test_large_command_becomes_visible_together_and_replays(self):
        changes = self.changes()
        observed = []
        self.client.hook = lambda writes: observed.append(len(self.open().query('operaciones.items')))
        self.store.transact(changes, 'large-order')
        self.assertEqual(set(observed), {0})
        self.assertEqual(len(self.open().query('operaciones.items')), 180)
        self.assertTrue(all(len(call) <= 3 for call in self.client.calls))
        calls = len(self.client.calls)
        self.open().transact(changes, 'large-order')
        self.assertEqual(len(self.client.calls), calls)
        with self.assertRaises(StorageConflict):
            self.open().transact(self.changes(181), 'large-order')

    def test_request_snapshot_and_update_delete(self):
        self.assertIsNone(self.store.get('operaciones.items', {'id': '0'}))
        other = self.open()
        other.transact(self.changes(2), 'initial')
        self.assertEqual(self.store.query('operaciones.items'), [])
        fresh = self.open()
        before = fresh.get('operaciones.items', {'id': '0'})
        fresh.transact([Mutation('operaciones.items', {'id': '0'}, before, {**before, 'amount': Decimal('2.50')}),
                        Mutation('operaciones.items', {'id': '1'}, fresh.get('operaciones.items', {'id': '1'}), None)], 'change')
        self.assertEqual(len(self.open().query('operaciones.items')), 1)
        self.assertEqual(fresh.get('operaciones.items', {'id': '0'})['amount'], Decimal('2.50'))
        with self.assertRaises(StorageConflict):
            self.store.transact(self.changes(1), 'stale')

    def test_interrupted_preparation_is_invisible_and_retryable(self):
        def fail(writes):
            if len(self.client.calls) == 2:
                raise RuntimeError('simulated interruption')
        self.client.hook = fail
        with self.assertRaises(RuntimeError):
            self.store.transact(self.changes(), 'interrupted')
        self.assertEqual(self.open().query('operaciones.items'), [])
        self.client.hook = None
        self.open().transact(self.changes(), 'interrupted')
        self.assertEqual(len(self.open().query('operaciones.items')), 180)

    def test_concurrent_commit_and_binding_change_reject_without_visibility(self):
        self.store.query('operaciones.items')
        self.open().transact(self.changes(1), 'winner')
        with self.assertRaises(StorageConflict):
            self.store.transact(self.changes(2), 'loser')
        self.assertEqual(len(self.open().query('operaciones.items')), 1)
        fresh = self.open()
        fresh.query('operaciones.items')
        self.client.rows['RUNTIME#STATE']['binding_version'] = {'N': '3'}
        with self.assertRaises(StorageConflict):
            fresh.transact([Mutation('operaciones.items', {'id': '2'}, None, {'id': '2'})], 'old-binding')
        with self.assertRaises(StorageNotActive):
            self.open().query('operaciones.items')

    def test_missing_protocol_and_foreign_scope_fail_closed(self):
        self.client.rows['RUNTIME#STATE'].pop('storage_protocol')
        with self.assertRaises(StorageNotActive):
            self.open().query('operaciones.items')
        self.client.rows['RUNTIME#STATE']['storage_protocol'] = {'S': 'standard-journal-v1'}
        with self.assertRaises(ValueError):
            self.store.transact([Mutation('operaciones.items', {'id': '1'}, None,
                {'id': '1', 'tenant_id': str(uuid4())})], 'foreign')
        self.assertEqual(self.client.calls, [])
