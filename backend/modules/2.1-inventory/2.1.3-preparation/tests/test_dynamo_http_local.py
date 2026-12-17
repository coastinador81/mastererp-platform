"""HTTP selection against real local DynamoDB; authentication/control plane mocked."""
from contextlib import contextmanager
import json
import os
from types import SimpleNamespace
from unittest import TestCase, skipUnless
from unittest.mock import Mock, patch
from uuid import uuid4

from preparation_api.handler import lambda_handler
import test_dynamo_preparation_local as local
from test_dynamo_preparation import COMPANY, TENANT, ACTOR, ORDER, NODE, LINE


@skipUnless(local.ENDPOINT, 'Requires isolated DynamoDB Local')
class PreparationHttpLocalTests(TestCase):
    def setUp(self):
        local.DynamoLocalPreparationTests.setUp(self)

    def test_http_binding_reads_dynamo_and_frozen_runtime_never_calls_sql_repository(self):
        self.repo.start(COMPANY, ORDER, {'node_id': NODE, 'order_version': 1})
        resource = str(uuid4())
        marker = {**self.marker, 'status': {'S': 'ACTIVE'}, 'binding_version': {'N': '1'}, 'resource_set_id': {'S': resource}}
        self.client.put_item(TableName=self.table, Item=marker)
        binding = {'tenant_id': TENANT, 'company_id': COMPANY, 'resource_set_id': resource, 'binding_version': 1,
            'binding_status': 'ACTIVE', 'resource_ref': 'local-salas', 'profile': 'STANDARD_SERVERLESS',
            'resource_status': 'ACTIVE', 'contract_version': 1, 'installation_status': 'ACTIVE',
            'environment': 'DEV', 'region': 'us-west-1'}
        connection = Mock()
        connection.execute.return_value.fetchall.return_value = [binding]
        connection.execute.return_value.fetchone.return_value = {'allowed': True}
        @contextmanager
        def transaction(**kwargs):
            yield connection
        event = {'headers': {'X-Tenant-Id': TENANT}, 'pathParameters': {'company_id': COMPANY, 'order_id': ORDER},
            'requestContext': {'http': {'method': 'GET', 'path': '/v1/preparations/order'},
                'authorizer': {'jwt': {'claims': {'iss': 'https://issuer.test', 'sub': 'verified-subject'}}}}}
        registry = {COMPANY: {'tenant_id': TENANT, 'resource_set_id': resource, 'resource_ref': 'local-salas',
            'binding_version': 1, 'table_arn': f'arn:aws:dynamodb:us-west-1:277352717693:table/{self.table}'}}
        env = {'STANDARD_OPERATIONAL_TARGETS': json.dumps(registry), 'STANDARD_AWS_ACCOUNT_ID': '277352717693',
               'STANDARD_ENVIRONMENT': 'DEV', 'AWS_REGION': 'us-west-1'}
        with patch.dict(os.environ, env), patch.dict('sys.modules', {'tenant_security.db': SimpleNamespace(db_connection=transaction)}), \
             patch('preparation_api.handler.resolve_auth', return_value=SimpleNamespace(user_id=ACTOR)), \
             patch('boto3.client', return_value=self.client), patch('preparation_api.storage.PreparationRepository') as sql:
            response = lambda_handler(event, None)
            self.assertEqual(response['statusCode'], 200)
            self.assertEqual(json.loads(response['body'])['order_id'], ORDER)
            update = {**event, 'body': json.dumps({'version': 1, 'status': 'DONE'}),
                'pathParameters': {**event['pathParameters'], 'line_id': LINE},
                'requestContext': {**event['requestContext'], 'http': {'method': 'PATCH', 'path': '/v1/preparations/order/items/line'}}}
            response = lambda_handler(update, None)
            self.assertEqual(response['statusCode'], 200)
            self.assertEqual(json.loads(response['body'])['version'], 2)
            self.assertEqual(self.store.query('operaciones.preparacion_lineas')[0]['estado'], 'DONE')
            self.client.put_item(TableName=self.table, Item={**marker, 'status': {'S': 'FROZEN'}})
            response = lambda_handler(event, None)
            self.assertEqual(response['statusCode'], 503)
            sql.assert_not_called()
        statements = [call.args[0] for call in connection.execute.call_args_list]
        self.assertFalse(any('operaciones.pedidos' in statement for statement in statements))

    def test_changing_resource_identity_at_same_version_rejects_stale_writer(self):
        from standard_serverless import BoundStore, Scope, Mutation, StorageNotActive
        resource = str(uuid4())
        store = BoundStore(self.client, self.table, Scope(TENANT, COMPANY, 1, resource))
        self.client.put_item(TableName=self.table, Item={**self.marker, 'status': {'S': 'ACTIVE'},
            'binding_version': {'N': '1'}, 'resource_set_id': {'S': str(uuid4())}})
        with self.assertRaises(StorageNotActive):
            store.transact([Mutation('runtime.test_records', {'id': 'stale'}, None, {'id': 'stale'})], 'stale-resource')
        self.assertIsNone(store.get('runtime.test_records', {'id': 'stale'}))
