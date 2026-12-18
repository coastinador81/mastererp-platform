"""Opt-in tests against a disposable DynamoDB Local instance; never AWS."""
import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from decimal import Decimal
from unittest import TestCase, skipUnless
from uuid import uuid4

import boto3
from botocore.config import Config
from standard_serverless.store import BoundStore, Mutation, Scope, StorageConflict


@skipUnless(os.environ.get('STANDARD_DYNAMO_LOCAL_ENDPOINT'), 'DynamoDB Local not configured')
class JournalLocalTests(TestCase):
    def setUp(self):
        endpoint = os.environ['STANDARD_DYNAMO_LOCAL_ENDPOINT']
        if not endpoint.startswith('http://127.0.0.1:'):
            raise ValueError('Local loopback endpoint required')
        self.client = boto3.client('dynamodb', endpoint_url=endpoint, region_name='us-west-1',
            aws_access_key_id='local', aws_secret_access_key='local', config=Config(retries={'max_attempts': 0}))
        self.table = 'journal-test-' + uuid4().hex
        self.client.create_table(TableName=self.table, BillingMode='PAY_PER_REQUEST',
            AttributeDefinitions=[{'AttributeName': field, 'AttributeType': 'S'} for field in ('PK', 'SK')],
            KeySchema=[{'AttributeName': 'PK', 'KeyType': 'HASH'}, {'AttributeName': 'SK', 'KeyType': 'RANGE'}])
        self.scope = Scope(str(uuid4()), str(uuid4()), 2, str(uuid4()))
        self.client.put_item(TableName=self.table, Item={
            'PK': {'S': self.scope.partition}, 'SK': {'S': 'RUNTIME#STATE'}, 'status': {'S': 'ACTIVE'},
            'binding_version': {'N': '2'}, 'resource_set_id': {'S': self.scope.resource_set_id},
            'storage_protocol': {'S': 'standard-journal-v1'}})

    def tearDown(self):
        self.client.delete_table(TableName=self.table)
        self.client.close()

    def store(self):
        return BoundStore(self.client, self.table, self.scope, protocol='standard-journal-v1')

    def test_large_commit_is_replayable_and_snapshot_isolation_rejects_stale_writer(self):
        old = self.store()
        self.assertEqual(old.query('operaciones.items'), [])
        mutations = [Mutation('operaciones.items', {'id': str(i)}, None,
            {'id': str(i), 'amount': Decimal('1.250001'), 'description': 'x' * 4000}) for i in range(200)]
        self.store().transact(mutations, 'large-200')
        self.assertEqual(len(self.store().query('operaciones.items')), 200)
        self.assertEqual(old.query('operaciones.items'), [])
        self.store().transact(mutations, 'large-200')
        with self.assertRaises(StorageConflict):
            old.transact([Mutation('operaciones.items', {'id': 'stale'}, None, {'id': 'stale'})], 'stale')
        fresh = self.store()
        before = fresh.get('operaciones.items', {'id': '0'})
        fresh.transact([Mutation('operaciones.items', {'id': '0'}, before, {**before, 'amount': Decimal('3.25')})], 'update')
        self.assertEqual(self.store().get('operaciones.items', {'id': '0'})['amount'], Decimal('3.25'))
        fresh.transact([Mutation('operaciones.items', {'id': '0'}, {**before, 'amount': Decimal('3.25')}, None)], 'delete')
        self.assertIsNone(self.store().get('operaciones.items', {'id': '0'}))

    def test_competing_large_writers_have_one_complete_winner(self):
        barrier = Barrier(2)
        client = self.client
        class CompetingClient:
            def __getattr__(self, name):
                return getattr(client, name)
            def transact_write_items(self, **request):
                if 'Update' in request['TransactItems'][0]:
                    barrier.wait(timeout=10)
                return client.transact_write_items(**request)
        def write(label):
            store = BoundStore(CompetingClient(), self.table, self.scope, protocol='standard-journal-v1')
            changes = [Mutation('operaciones.items', {'id': str(i)}, None, {'id': str(i), 'winner': label}) for i in range(120)]
            try:
                store.transact(changes, 'concurrent-' + label)
                return True
            except StorageConflict:
                return False
        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(write, ('a', 'b')))
        self.assertEqual(sorted(results), [False, True])
        rows = self.store().query('operaciones.items')
        self.assertEqual(len(rows), 120)
        self.assertEqual(len({r['winner'] for r in rows}), 1)

    def test_full_backup_restore_includes_journal_and_runtime(self):
        self.store().transact([Mutation('operaciones.items', {'id': str(i)}, None,
            {'id': str(i), 'quantity': Decimal('0.123456')}) for i in range(150)], 'backup-fixture')
        backup, args = [], {'TableName': self.table, 'ConsistentRead': True}
        while True:
            page = self.client.scan(**args)
            backup.extend(page['Items'])
            if not page.get('LastEvaluatedKey'):
                break
            args['ExclusiveStartKey'] = page['LastEvaluatedKey']
        restored = 'restored-' + uuid4().hex
        self.client.create_table(TableName=restored, BillingMode='PAY_PER_REQUEST',
            AttributeDefinitions=[{'AttributeName': f, 'AttributeType': 'S'} for f in ('PK', 'SK')],
            KeySchema=[{'AttributeName': 'PK', 'KeyType': 'HASH'}, {'AttributeName': 'SK', 'KeyType': 'RANGE'}])
        try:
            for offset in range(0, len(backup), 25):
                pending = {restored: [{'PutRequest': {'Item': item}} for item in backup[offset:offset+25]]}
                while pending:
                    pending = self.client.batch_write_item(RequestItems=pending).get('UnprocessedItems', {})
            store = BoundStore(self.client, restored, self.scope, protocol='standard-journal-v1')
            self.assertEqual(sorted(store.query('operaciones.items'), key=lambda r: r['id']),
                             sorted(self.store().query('operaciones.items'), key=lambda r: r['id']))
        finally:
            self.client.delete_table(TableName=restored)
