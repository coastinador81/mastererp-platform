import json
import unittest
from decimal import Decimal
from unittest.mock import Mock
from botocore.exceptions import ClientError
from standard_serverless.store import BoundStore, Mutation, Scope, StorageConflict, StorageNotActive, wire

TENANT='672a0493-5912-4a0d-8059-476f3289d631'
COMPANY='8eea4288-9bfb-4968-87a4-b04ccc4203c4'


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.client=Mock(); self.store=BoundStore(self.client,'dedicated-dev-table',Scope(TENANT,COMPANY,2))

    def test_key_matches_importer_snapshot_format_and_exact_decimal(self):
        key=self.store.key('catalogo.productos',{'id':'product'})
        self.assertTrue(key['SK']['S'].startswith('SNAPSHOT#catalogo.productos#'))
        self.assertEqual(wire({'price':Decimal('0.10000000000000000001')})['M']['price']['N'],'0.10000000000000000001')
        with self.assertRaises(ValueError): wire({'price':0.1})

    def test_cannot_read_or_write_different_scope(self):
        with self.assertRaises(ValueError): self.store.get('catalogo.productos',{'tenant_id':COMPANY,'id':'p'})
        mutation=Mutation('catalogo.productos',{'id':'p'},None,{'id':'p','tenant_id':COMPANY})
        with self.assertRaises(ValueError): self.store.transact([mutation],'request')
        self.client.transact_write_items.assert_not_called()

    def test_consistent_paginated_query_stays_in_bound_partition(self):
        key=self.store.key('catalogo.productos',{'id':'p'})
        item={**key,'sourceTable':{'S':'catalogo.productos'},'record':wire({'id':'p','tenant_id':TENANT})}
        self.client.query.side_effect=[{'Items':[item],'LastEvaluatedKey':key},{'Items':[]}]
        self.assertEqual(len(self.store.query('catalogo.productos')),1)
        self.assertTrue(self.client.query.call_args.kwargs['ConsistentRead'])
        self.assertEqual(self.client.query.call_args.kwargs['ExpressionAttributeValues'][':pk']['S'],self.store.scope.partition)

    def test_binding_guard_and_old_record_check_share_atomic_transaction(self):
        old={'id':'p','price':Decimal('1.00')};new={'id':'p','price':Decimal('2.00')}
        self.store.transact([Mutation('catalogo.productos',{'id':'p'},old,new)],'stable-request')
        args=self.client.transact_write_items.call_args.kwargs
        self.assertEqual(args['ClientRequestToken'],'stable-request')
        self.assertEqual(args['TransactItems'][0]['ConditionCheck']['Key']['SK']['S'],'RUNTIME#STATE')
        self.assertEqual(args['TransactItems'][1]['Put']['ExpressionAttributeValues'][':before'],wire(old))

    def test_duplicate_records_and_oversized_transaction_are_rejected_before_network(self):
        mutation=Mutation('catalogo.productos',{'id':'p'},None,{'id':'p'})
        for values in [[mutation,mutation],[mutation]*100]:
            with self.assertRaises(ValueError): self.store.transact(values,'request')
        self.client.transact_write_items.assert_not_called()

    def test_inactive_or_stale_runtime_binding_never_falls_back(self):
        self.client.transact_write_items.side_effect=ClientError({'Error':{'Code':'TransactionCanceledException'},'CancellationReasons':[{'Code':'ConditionalCheckFailed'}]},'TransactWriteItems')
        with self.assertRaises(StorageNotActive): self.store.transact([Mutation('catalogo.productos',{'id':'p'},None,{'id':'p'})],'request')

    def test_concurrent_change_is_an_explicit_conflict(self):
        self.client.transact_write_items.side_effect=ClientError({'Error':{'Code':'TransactionCanceledException'},'CancellationReasons':[{'Code':'None'},{'Code':'ConditionalCheckFailed'}]},'TransactWriteItems')
        with self.assertRaises(StorageConflict): self.store.transact([Mutation('catalogo.productos',{'id':'p'},None,{'id':'p'})],'request')

    def test_absent_guard_is_checked_in_the_same_transaction_without_creating_a_row(self):
        self.store.transact([Mutation('operaciones.preparaciones', {'pedido_id':'order'}, None, None)], 'absence')
        request=self.client.transact_write_items.call_args.kwargs['TransactItems'][1]
        self.assertIn('ConditionCheck',request)
        self.assertEqual(request['ConditionCheck']['ConditionExpression'],'attribute_not_exists(PK) AND attribute_not_exists(SK)')


if __name__=='__main__': unittest.main()
