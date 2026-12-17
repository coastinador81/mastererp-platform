"""Opt-in immutable commit journal for operations larger than one DDB transaction.

All writers of a binding must use this protocol. Snapshot rows remain the base;
prepared chunks are invisible until an atomic commit advances the runtime head.
Readers pin that head, so a request cannot observe half a committed operation.
"""
from copy import deepcopy
import hashlib
import json

from botocore.exceptions import ClientError
from .store import DESERIALIZER, StorageConflict, wire


PROTOCOL = 'standard-journal-v1'
CHUNK_BYTES = 350 * 1024


class Journal:
    def __init__(self, storage, runtime):
        self.storage, self.runtime = storage, runtime
        self.head = int(runtime.get('journal_revision', {'N': '0'})['N'])
        self.overlay = None

    def key(self, suffix):
        return {'PK': {'S': self.storage.scope.partition}, 'SK': {'S': suffix}}

    def guard(self):
        scope = self.storage.scope
        names = {'#status': 'status', '#protocol': 'storage_protocol'}
        values = {':active': {'S': 'ACTIVE'}, ':version': {'N': str(scope.binding_version)},
                  ':protocol': {'S': PROTOCOL}, ':head': {'N': str(self.head)}, ':zero': {'N': '0'}}
        condition = ('#status=:active AND binding_version=:version AND #protocol=:protocol AND '
                     '(journal_revision=:head OR (attribute_not_exists(journal_revision) AND :head=:zero))')
        if scope.resource_set_id:
            condition += ' AND resource_set_id=:resource'
            values[':resource'] = {'S': scope.resource_set_id}
        return {'TableName': self.storage.table_name, 'Key': self.key('RUNTIME#STATE'),
                'ConditionExpression': condition, 'ExpressionAttributeNames': names,
                'ExpressionAttributeValues': values}

    def _scan(self):
        request = {'TableName': self.storage.table_name, 'ConsistentRead': True,
                   'KeyConditionExpression': 'PK=:pk AND begins_with(SK,:prefix)',
                   'ExpressionAttributeValues': {':pk': {'S': self.storage.scope.partition},
                                                 ':prefix': {'S': 'JOURNAL#COMMIT#'}}}
        while True:
            page = self.storage.client.query(**request)
            yield from page.get('Items', [])
            if not page.get('LastEvaluatedKey'):
                return
            request['ExclusiveStartKey'] = page['LastEvaluatedKey']

    def changes(self):
        if self.overlay is not None:
            return self.overlay
        overlay, revisions = {}, set()
        for commit in self._scan():
            value = DESERIALIZER.deserialize(commit['record'])
            revision = int(value['revision'])
            if revision > self.head:
                continue
            if revision in revisions or revision < 1:
                raise StorageConflict('Invalid journal revision chain')
            revisions.add(revision)
            for index in range(int(value['chunks'])):
                chunk = self.storage.client.get_item(TableName=self.storage.table_name,
                    Key=self.key(f"JOURNAL#CHUNK#{value['token']}#{index:06d}"),
                    ConsistentRead=True).get('Item')
                if chunk is None or chunk.get('fingerprint', {}).get('S') != value['fingerprint']:
                    raise StorageConflict('Committed journal chunk is missing or differs')
                for change in DESERIALIZER.deserialize(chunk['record']):
                    if change['after'] is not None:
                        self.storage._scope_guard(change['after'])
                    identity = self.storage.key(change['table'], change['key'])['SK']['S']
                    previous = overlay.get(identity)
                    if previous is None or previous[0] < revision:
                        overlay[identity] = (revision, change)
        if revisions != set(range(1, self.head + 1)):
            raise StorageConflict('Journal revision chain is incomplete')
        self.overlay = overlay
        return overlay

    def get(self, table, primary, base):
        identity = self.storage.key(table, primary)['SK']['S']
        change = self.changes().get(identity)
        return deepcopy(change[1]['after']) if change else base()

    def query(self, table, rows):
        for _, change in self.changes().values():
            if change['table'] != table:
                continue
            rows = [row for row in rows if not all(row.get(k) == v for k, v in change['key'].items())]
            if change['after'] is not None:
                rows.append(deepcopy(change['after']))
        return rows

    def transact(self, mutations, token):
        if not mutations:
            raise ValueError('Empty operation')
        # Validate exact source identity, value sizes and duplicate targets first.
        identities = []
        records = []
        for mutation in mutations:
            self.storage._request(mutation)
            identity = self.storage.key(mutation.table, mutation.key)['SK']['S']
            identities.append(identity)
            records.append({'table': mutation.table, 'key': mutation.key,
                            'before': mutation.before, 'after': mutation.after})
        if len(set(identities)) != len(identities):
            raise ValueError('Duplicate journal target')
        fingerprint = hashlib.sha256(json.dumps(wire(records), sort_keys=True,
            separators=(',', ':')).encode()).hexdigest()
        receipt_key = self.key(f'JOURNAL#TOKEN#{token}')
        prior = self.storage.client.get_item(TableName=self.storage.table_name, Key=receipt_key,
                                             ConsistentRead=True).get('Item')
        if prior:
            if (prior.get('fingerprint', {}).get('S') != fingerprint
                    or prior.get('binding_version', {}).get('N') != str(self.storage.scope.binding_version)):
                raise StorageConflict('Journal token belongs to another operation')
            return
        for mutation in mutations:
            if self.storage.get(mutation.table, mutation.key) != mutation.before:
                raise StorageConflict('Journal command observed a conflicting record')
        chunks, chunk = [], []
        for record in records:
            if record['before'] == record['after']:
                continue  # The pinned revision guards reads without copying unchanged data.
            record = {key: value for key, value in record.items() if key != 'before'}
            candidate = chunk + [record]
            if len(json.dumps(wire(candidate)).encode()) > CHUNK_BYTES:
                if not chunk:
                    raise ValueError('Journal record requires object storage')
                chunks.append(chunk)
                chunk = [record]
                if len(json.dumps(wire(chunk)).encode()) > CHUNK_BYTES:
                    raise ValueError('Journal record requires object storage')
            else:
                chunk = candidate
        if chunk:
            chunks.append(chunk)
        try:
            for index, chunk in enumerate(chunks):
                item = {**self.key(f'JOURNAL#CHUNK#{token}#{index:06d}'),
                        'fingerprint': {'S': fingerprint}, 'record': wire(chunk)}
                self.storage.client.transact_write_items(TransactItems=[
                    {'ConditionCheck': self.guard()}, {'Put': {
                        'TableName': self.storage.table_name, 'Item': item,
                        'ConditionExpression': 'attribute_not_exists(PK) OR (#item=:same AND fingerprint=:fingerprint)',
                        'ExpressionAttributeNames': {'#item': 'record'},
                        'ExpressionAttributeValues': {':same': wire(chunk), ':fingerprint': {'S': fingerprint}}}}])
            revision = self.head + 1
            receipt = {**receipt_key, 'fingerprint': {'S': fingerprint},
                       'binding_version': {'N': str(self.storage.scope.binding_version)}}
            commit = {**self.key(f'JOURNAL#COMMIT#{revision:020d}'), 'record': wire({
                'revision': revision, 'token': token, 'fingerprint': fingerprint, 'chunks': len(chunks)})}
            update = self.guard()
            update['UpdateExpression'] = 'SET journal_revision=:next'
            update['ExpressionAttributeValues'][':next'] = {'N': str(revision)}
            self.storage.client.transact_write_items(TransactItems=[{'Update': update},
                {'Put': {'TableName': self.storage.table_name, 'Item': commit,
                         'ConditionExpression': 'attribute_not_exists(PK)'}},
                {'Put': {'TableName': self.storage.table_name, 'Item': receipt,
                         'ConditionExpression': 'attribute_not_exists(PK)'}}])
        except ClientError as error:
            if error.response.get('Error', {}).get('Code') in (
                    'TransactionCanceledException', 'ConditionalCheckFailedException'):
                raise StorageConflict('Journal revision or runtime binding changed; retry the command') from None
            raise
        # A caller that executes multiple commands in one request sees its commit.
        self.head = revision
        self.overlay = None
