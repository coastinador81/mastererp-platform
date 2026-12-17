import json
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch
from uuid import uuid4

from botocore.exceptions import ClientError
from standard_serverless.probe import storage_probe


class ProbeTests(TestCase):
    def test_http_events_and_unregistered_companies_never_reach_dynamodb(self):
        with patch('standard_serverless.probe.boto3.client') as client:
            self.assertIsNone(storage_probe({'requestContext': {}, 'body': '{}'}, None))
            self.assertEqual(storage_probe({'action': 'standard.storage.probe', 'company_id': str(uuid4()),
                                           'requestContext': {}}, None)['status'], 'REJECTED')
            self.assertEqual(storage_probe({'action': 'standard.storage.probe', 'company_id': str(uuid4())}, None)['status'], 'FAILED')
            client.assert_not_called()

    def test_real_role_check_only_reads_and_checks_runtime_never_writes_records(self):
        company, tenant, resource = [str(uuid4()) for _ in range(3)]
        arn = 'arn:aws:lambda:us-west-1:277352717693:function:mastererp-dev-nexus-authority'
        target = {'tenant_id': tenant, 'resource_set_id': resource, 'binding_version': 2,
                  'table_arn': 'arn:aws:dynamodb:us-west-1:277352717693:table/test-operations'}
        env = {'AWS_REGION': 'us-west-1', 'STANDARD_AWS_ACCOUNT_ID': '277352717693',
               'STANDARD_OPERATIONAL_TARGETS': json.dumps({company: target}),
               'STANDARD_STORAGE_PROTOCOL': 'standard-journal-v1'}
        client = Mock()
        runtime = {'status': {'S': 'FROZEN'}, 'binding_version': {'N': '2'},
                   'resource_set_id': {'S': resource}, 'storage_protocol': {'S': 'standard-journal-v1'}}
        client.get_item.side_effect = [{'Item': runtime}, ClientError({'Error': {'Code': 'AccessDeniedException'}}, 'GetItem')]
        with patch.dict('os.environ', env, clear=True), patch('standard_serverless.probe.boto3.client', return_value=client):
            result = storage_probe({'action': 'standard.storage.probe', 'company_id': company},
                                   SimpleNamespace(invoked_function_arn=arn))
        self.assertEqual(result['status'], 'PASSED')
        self.assertTrue(result['other_partition_denied'])
        operations = client.transact_write_items.call_args.kwargs['TransactItems']
        self.assertEqual(len(operations), 1)
        self.assertEqual(set(operations[0]), {'ConditionCheck'})
        self.assertTrue(all(c[0] in ('get_item', 'query', 'transact_write_items') for c in client.method_calls))
