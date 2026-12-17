from copy import deepcopy
from unittest import TestCase
from unittest.mock import Mock
from uuid import uuid4

from standard_serverless import StorageNotActive
from standard_serverless import Mutation
from standard_serverless.routing import resolve_target, open_store


class RoutingTests(TestCase):
    def setUp(self):
        self.tenant, self.company, self.resource = [str(uuid4()) for _ in range(3)]
        self.connection = Mock()
        self.binding = {'tenant_id': self.tenant, 'company_id': self.company, 'resource_set_id': self.resource,
            'binding_version': 3, 'binding_status': 'ACTIVE', 'resource_ref': 'salas-staging',
            'profile': 'STANDARD_SERVERLESS', 'resource_status': 'ACTIVE', 'contract_version': 1,
            'installation_status': 'ACTIVE', 'environment': 'DEV', 'region': 'us-west-1'}
        self.target = {'tenant_id': self.tenant, 'resource_set_id': self.resource, 'binding_version': 3,
            'resource_ref': 'salas-staging', 'table_arn': 'arn:aws:dynamodb:us-west-1:277352717693:table/salas-operations'}

    def resolve(self, binding=True, registry=True):
        rows = [self.binding] if binding is True else binding or []
        self.connection.execute.return_value.fetchall.return_value = rows
        values = {self.company: self.target} if registry is True else registry
        return resolve_target(self.connection, self.tenant, self.company, values,
                              account='277352717693', environment='DEV', region='us-west-1')

    def test_active_binding_and_server_registry_resolve_exact_company(self):
        result = self.resolve()
        self.assertEqual(result.table, 'salas-operations')
        self.assertEqual(result.scope.company_id, self.company)
        self.assertEqual(result.scope.binding_version, 3)
        self.assertEqual(result.scope.resource_set_id, self.resource)
        self.assertEqual(self.connection.execute.call_args.args[1], (self.tenant, self.company))

    def test_legacy_company_is_selected_only_without_standard_binding_or_target(self):
        self.assertIsNone(self.resolve(binding=False, registry={}))
        self.binding['profile'] = 'SCALE_RELATIONAL'
        self.assertIsNone(self.resolve(registry={}))
        with self.assertRaises(StorageNotActive): self.resolve()

    def test_missing_target_or_binding_never_falls_back_for_selected_company(self):
        with self.assertRaises(StorageNotActive): self.resolve(registry={})
        with self.assertRaises(StorageNotActive): self.resolve(binding=False)

    def test_invalid_lifecycle_versions_and_scope_are_rejected(self):
        original = deepcopy(self.binding)
        for field, value in [('binding_status', 'MIGRATING'), ('resource_status', 'VALIDATING'),
            ('installation_status', 'SUSPENDED'), ('contract_version', 2), ('binding_version', 4),
            ('tenant_id', str(uuid4())), ('company_id', str(uuid4())), ('resource_set_id', str(uuid4())),
            ('environment', 'PRODUCTION'), ('region', 'us-west-2')]:
            with self.subTest(field=field), self.assertRaises(StorageNotActive):
                self.binding = {**original, field: value}
                self.resolve()

    def test_target_cannot_choose_another_account_region_table_path_or_tenant(self):
        original = deepcopy(self.target)
        for field, value in [('table_arn', 'arn:aws:dynamodb:us-west-2:277352717693:table/salas'),
            ('table_arn', 'arn:aws:dynamodb:us-west-1:000000000000:table/salas'),
            ('table_arn', 'arn:aws:dynamodb:us-west-1:277352717693:table/salas/index/x'),
            ('tenant_id', str(uuid4())), ('binding_version', True), ('resource_ref', 'another')]:
            with self.subTest(field=field, value=value), self.assertRaises(StorageNotActive):
                self.target = {**original, field: value}
                self.resolve()

    def test_ambiguous_binding_is_not_selected(self):
        with self.assertRaises(StorageNotActive): self.resolve(binding=[self.binding, self.binding])

    def test_reads_require_strongly_consistent_active_runtime_marker(self):
        target = self.resolve()
        client = Mock()
        valid = {'status': {'S': 'ACTIVE'}, 'binding_version': {'N': '3'}, 'resource_set_id': {'S': self.resource}}
        client.get_item.return_value = {'Item': valid}
        self.assertEqual(open_store(client, target).scope, target.scope)
        self.assertTrue(client.get_item.call_args.kwargs['ConsistentRead'])
        for marker in [{}, {**valid, 'status': {'S': 'FROZEN'}}, {**valid, 'binding_version': {'N': '2'}},
                       {**valid, 'resource_set_id': {'S': str(uuid4())}}]:
            with self.subTest(marker=marker), self.assertRaises(StorageNotActive):
                client.get_item.return_value = {'Item': marker}
                open_store(client, target)

    def test_runtime_writes_guard_resource_identity_as_well_as_binding_version(self):
        target = self.resolve()
        client = Mock()
        client.get_item.return_value = {'Item': {'status': {'S': 'ACTIVE'}, 'binding_version': {'N': '3'},
                                               'resource_set_id': {'S': self.resource}}}
        store = open_store(client, target)
        store.transact([Mutation('runtime.test_records', {'id': 'one'}, None, {'id': 'one'})], 'token')
        guard = client.transact_write_items.call_args.kwargs['TransactItems'][0]['ConditionCheck']
        self.assertIn('resource_set_id=:resource', guard['ConditionExpression'])
        self.assertEqual(guard['ExpressionAttributeValues'][':resource'], {'S': self.resource})
