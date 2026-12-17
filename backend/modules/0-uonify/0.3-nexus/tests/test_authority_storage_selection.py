from contextlib import contextmanager
from decimal import Decimal
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch
from uuid import uuid4

from nexus_api import authority_handler
from standard_serverless.store import StorageNotActive


class AuthorityStorageSelectionTests(TestCase):
    def payload(self):
        return {'command': 'connection', 'values': {'company_id': str(uuid4()), 'provider': 'STRIPE'},
                'event': {'headers': {'x-tenant-id': str(uuid4())},
                          'requestContext': {'authorizer': {'jwt': {'claims': {
                              'iss': 'https://issuer.example', 'sub': 'verified-subject'}}}}}}

    def call(self, selection=None, failure=None):
        connection = Mock()
        @contextmanager
        def transaction(**kwargs):
            yield connection
        with patch('tenant_security.db.db_connection', transaction), \
             patch.object(authority_handler, 'resolve_auth', return_value=SimpleNamespace(user_id=uuid4())), \
             patch('nexus_api.standard_authority.dispatch', return_value=selection, side_effect=failure), \
             patch.object(authority_handler, '_execute', return_value={'status': 'LEGACY'}) as execute:
            response = authority_handler.lambda_handler(self.payload(), None)
            return response, execute, connection

    def test_relational_selection_uses_legacy_repository(self):
        response, execute, _ = self.call((False, None))
        self.assertTrue(response['ok'])
        self.assertEqual(response['value']['status'], 'LEGACY')
        execute.assert_called_once()

    def test_standard_selection_never_executes_sql_operational_repository(self):
        response, execute, connection = self.call((True, {'status': 'CONNECTED', 'version': Decimal('3')}))
        self.assertEqual(response, {'ok': True, 'value': {'status': 'CONNECTED', 'version': 3}})
        execute.assert_not_called()
        queries = [call.args[0] for call in connection.execute.call_args_list]
        self.assertEqual(queries, ["SELECT set_config('app.current_user_id',%s,true)"])

    def test_incomplete_standard_configuration_does_not_fall_back(self):
        response, execute, _ = self.call(failure=StorageNotActive('missing runtime'))
        self.assertFalse(response['ok'])
        self.assertEqual(response['error']['code'], 'provider_configuration_required')
        execute.assert_not_called()

    def test_standard_denial_does_not_fall_back(self):
        response, execute, _ = self.call(failure=PermissionError('another company'))
        self.assertFalse(response['ok'])
        self.assertEqual(response['error']['code'], 'forbidden')
        execute.assert_not_called()
