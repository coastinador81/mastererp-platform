from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock
from standard_serverless.commands import Command
from standard_serverless import StorageConflict

ACTOR='00000000-0000-0000-0000-000000000001'


class CommandTests(TestCase):
    def setUp(self):
        self.store=Mock();self.store.scope=SimpleNamespace(tenant_id='tenant')
        self.store.get.return_value=None
    def test_replay_preserves_response_and_never_writes(self):
        command=Command(self.store,ACTOR,'operations.orders.transition','key',{'version':2})
        self.assertEqual(command.replay(),(False,None))
        mutation=command.mutation('order',{'status':'CONFIRMED'})
        self.store.get.return_value=mutation.after
        self.assertEqual(command.replay(),(True,{'status':'CONFIRMED'}))
        self.store.transact.assert_not_called()
    def test_key_cannot_cross_actor_operation_payload_or_legacy_format(self):
        first=Command(self.store,ACTOR,'operations.orders.transition','key',{'version':2})
        self.store.get.return_value=first.mutation('order',{}).after
        for actor,operation,payload in [('00000000-0000-0000-0000-000000000002',first.operation,{'version':2}),
                                       (ACTOR,'other',{'version':2}),(ACTOR,first.operation,{'version':3})]:
            with self.assertRaises(StorageConflict):Command(self.store,actor,operation,'key',payload).replay()
        self.store.get.return_value.pop('fingerprint_format')
        with self.assertRaises(StorageConflict):first.replay()
