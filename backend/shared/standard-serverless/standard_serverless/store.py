"""Scoped, strongly consistent DynamoDB records with optimistic transactions.

This is not an authorization boundary: services must authenticate/authorize first.
No record is written without the active runtime binding condition in that txn.
"""
from dataclasses import dataclass
from decimal import Decimal
import hashlib
import json
import os
import re
from typing import Any
from uuid import UUID
from boto3.dynamodb.types import TypeDeserializer, TypeSerializer
from botocore.exceptions import ClientError

TABLE = re.compile(r'^[a-z][a-z0-9_]*\.[a-z][a-z0-9_]*$')
SERIALIZER, DESERIALIZER = TypeSerializer(), TypeDeserializer()


class StorageConflict(RuntimeError):
    pass


class StorageNotActive(RuntimeError):
    pass


def validate_value(value):
    if isinstance(value, float):
        raise ValueError('Floats are not an exact storage amount; use Decimal')
    if isinstance(value, Decimal) and not value.is_finite():
        raise ValueError('Non-finite number')
    if isinstance(value, dict):
        if any(not isinstance(key, str) or not key for key in value):
            raise ValueError('Invalid document key')
        for item in value.values(): validate_value(item)
    if isinstance(value, (list, tuple)):
        for item in value: validate_value(item)
    if isinstance(value, (set, bytes, bytearray)):
        raise ValueError('Use canonical JSON-compatible records')


def wire(value):
    validate_value(value)
    return SERIALIZER.serialize(value)


@dataclass(frozen=True)
class Scope:
    tenant_id: str
    company_id: str
    binding_version: int
    resource_set_id: str | None = None

    def __post_init__(self):
        if str(UUID(self.tenant_id)) != self.tenant_id or str(UUID(self.company_id)) != self.company_id:
            raise ValueError('Canonical UUID scope required')
        if type(self.binding_version) is not int or self.binding_version < 1:
            raise ValueError('Positive binding version required')
        if self.resource_set_id is not None and str(UUID(self.resource_set_id)) != self.resource_set_id:
            raise ValueError('Canonical resource set UUID required')

    @property
    def partition(self):
        return f'TENANT#{self.tenant_id}#COMPANY#{self.company_id}'


@dataclass(frozen=True)
class Mutation:
    """Optimistic write; before=None/after=None guards an absent record."""
    table: str
    key: dict[str, Any]
    before: dict[str, Any] | None
    after: dict[str, Any] | None


class BoundStore:
    def __init__(self, client, table_name: str, scope: Scope, *, protocol=None):
        if not re.fullmatch(r'[a-zA-Z0-9_.-]{3,255}', table_name):
            raise ValueError('Invalid server-resolved table')
        self.client, self.table_name, self.scope = client, table_name, scope
        self.protocol = protocol or os.environ.get('STANDARD_STORAGE_PROTOCOL', 'direct-v1')
        if self.protocol not in ('direct-v1', 'standard-journal-v1'):
            raise StorageNotActive('Unknown storage protocol')
        self._journal_instance = None

    def _journal(self):
        if self.protocol == 'direct-v1':
            return None
        if self._journal_instance is None:
            from .journal import Journal, PROTOCOL
            runtime = self.client.get_item(TableName=self.table_name, ConsistentRead=True,
                Key={'PK': {'S': self.scope.partition}, 'SK': {'S': 'RUNTIME#STATE'}}).get('Item', {})
            if (runtime.get('storage_protocol', {}).get('S') != PROTOCOL
                    or runtime.get('status', {}).get('S') != 'ACTIVE'
                    or runtime.get('binding_version', {}).get('N') != str(self.scope.binding_version)
                    or self.scope.resource_set_id and runtime.get('resource_set_id', {}).get('S') != self.scope.resource_set_id):
                raise StorageNotActive('Journal runtime does not match the active binding')
            self._journal_instance = Journal(self, runtime)
        return self._journal_instance

    def key(self, table, primary):
        if not isinstance(table, str) or not TABLE.fullmatch(table) or not isinstance(primary, dict) or not primary:
            raise ValueError('Explicit source table and primary key required')
        if any(value is None or isinstance(value, (dict, list, tuple, bool)) for value in primary.values()):
            raise ValueError('Invalid source primary key')
        self._scope_guard(primary)
        encoded = json.dumps(wire(primary), ensure_ascii=False, sort_keys=True, separators=(',', ':'))
        suffix = hashlib.sha256(encoded.encode()).hexdigest()
        return {'PK': {'S': self.scope.partition}, 'SK': {'S': f'SNAPSHOT#{table}#{suffix}'}}

    def _scope_guard(self, record):
        for field, expected in [('tenant_id', self.scope.tenant_id), ('empresa_id', self.scope.company_id), ('company_id', self.scope.company_id)]:
            if field in record and record[field] != expected:
                raise ValueError('Record crosses bound company scope')

    def get(self, table, primary):
        journal = self._journal()
        if journal:
            return journal.get(table, primary, lambda: self._base_get(table, primary))
        return self._base_get(table, primary)

    def _base_get(self, table, primary):
        key = self.key(table, primary)
        item = self.client.get_item(TableName=self.table_name, Key=key, ConsistentRead=True).get('Item')
        if item is None: return None
        if item.get('sourceTable', {}).get('S') != table or item.get('sourceKey') != wire(primary):
            raise StorageConflict('Stored source identity differs')
        value = DESERIALIZER.deserialize(item['record'])
        self._scope_guard(value)
        return value

    def query(self, table):
        journal = self._journal()
        rows = self._base_query(table)
        return journal.query(table, rows) if journal else rows

    def _base_query(self, table):
        if not isinstance(table, str) or not TABLE.fullmatch(table):
            raise ValueError('Invalid source table')
        args = {'TableName': self.table_name, 'ConsistentRead': True,
                'KeyConditionExpression': 'PK=:pk AND begins_with(SK,:prefix)',
                'ExpressionAttributeValues': {':pk': {'S': self.scope.partition}, ':prefix': {'S': f'SNAPSHOT#{table}#'}}}
        records = []
        while True:
            page = self.client.query(**args)
            for item in page.get('Items', []):
                if item.get('PK', {}).get('S') != self.scope.partition or item.get('sourceTable', {}).get('S') != table:
                    raise StorageConflict('Query returned a different scope')
                value = DESERIALIZER.deserialize(item['record'])
                self._scope_guard(value)
                records.append(value)
            if not page.get('LastEvaluatedKey'): return records
            args['ExclusiveStartKey'] = page['LastEvaluatedKey']

    def _request(self, mutation):
        key = self.key(mutation.table, mutation.key)
        args = {'TableName': self.table_name}
        if mutation.before is None:
            args['ConditionExpression'] = 'attribute_not_exists(PK) AND attribute_not_exists(SK)'
            if mutation.after is None:
                args['Key'] = key
                return {'ConditionCheck': args}
        else:
            self._scope_guard(mutation.before)
            args.update(ConditionExpression='#record=:before', ExpressionAttributeNames={'#record': 'record'},
                        ExpressionAttributeValues={':before': wire(mutation.before)})
        if mutation.after is None:
            args['Key'] = key
            return {'Delete': args}
        self._scope_guard(mutation.after)
        if any(mutation.after.get(field) != value for field, value in mutation.key.items()):
            raise ValueError('Primary key differs from record')
        args['Item'] = {**key, 'sourceTable': {'S': mutation.table}, 'sourceKey': wire(mutation.key),
                        'record': wire(mutation.after), 'format': {'S': 'standard-snapshot-staging-v1'}}
        if len(json.dumps(args['Item'], ensure_ascii=False).encode()) > 300 * 1024:
            raise ValueError('Large record requires explicit object storage')
        return {'Put': args}

    def transact(self, mutations, request_token):
        if not re.fullmatch(r'[a-zA-Z0-9_-]{1,36}', request_token):
            raise ValueError('Stable transaction idempotency token required')
        mutations = list(mutations)
        journal = self._journal()
        if journal:
            return journal.transact(mutations, request_token)
        if not 1 <= len(mutations) <= 99:
            raise ValueError('Atomic operation exceeds binding transaction contract')
        keys = [tuple(self.key(m.table, m.key)[field]['S'] for field in ('PK', 'SK')) for m in mutations]
        if len(keys) != len(set(keys)):
            raise ValueError('Combine writes for the same record before transaction')
        marker = {'PK': {'S': self.scope.partition}, 'SK': {'S': 'RUNTIME#STATE'}}
        guard = {'ConditionCheck': {'TableName': self.table_name, 'Key': marker,
                 'ConditionExpression': '#status=:active AND binding_version=:version AND (attribute_not_exists(storage_protocol) OR storage_protocol=:protocol)',
                 'ExpressionAttributeNames': {'#status': 'status'},
                 'ExpressionAttributeValues': {':active': {'S': 'ACTIVE'}, ':version': {'N': str(self.scope.binding_version)}, ':protocol': {'S': 'direct-v1'}}}}
        if self.scope.resource_set_id is not None:
            guard['ConditionCheck']['ConditionExpression'] += ' AND resource_set_id=:resource'
            guard['ConditionCheck']['ExpressionAttributeValues'][':resource'] = {'S': self.scope.resource_set_id}
        requests = [guard] + [self._request(mutation) for mutation in mutations]
        if len(json.dumps(requests, ensure_ascii=False).encode()) > 3 * 1024 * 1024:
            raise ValueError('Atomic operation exceeds transaction size contract')
        try:
            self.client.transact_write_items(TransactItems=requests, ClientRequestToken=request_token)
        except ClientError as error:
            code = error.response.get('Error', {}).get('Code')
            if code == 'TransactionCanceledException':
                reasons = error.response.get('CancellationReasons', [])
                if reasons and reasons[0].get('Code') == 'ConditionalCheckFailed':
                    raise StorageNotActive('Runtime binding is not active at this version') from None
                raise StorageConflict('Concurrent change or invalid transaction precondition') from None
            raise
