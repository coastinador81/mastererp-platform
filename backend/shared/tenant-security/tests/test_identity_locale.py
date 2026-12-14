import unittest
from contextlib import contextmanager
from unittest.mock import Mock, patch
from tenant_security import identity_access as access

TENANT = '72000000-0000-0000-0000-000000000001'
ACTOR = '71000000-0000-0000-0000-000000000001'


class IdentityLocaleTests(unittest.TestCase):
    def connection(self, connection):
        @contextmanager
        def opened():
            yield connection
        return opened

    def test_locale_is_read_after_membership_for_only_the_resolved_actor(self):
        connection = Mock()
        connection.run.side_effect = [None, [[{'tenant_id': TENANT}]], [['pt-PT', 'es-VE']]]
        with patch.object(access, 'application_connection', self.connection(connection)), \
                patch.object(access, '_set_actor', return_value=ACTOR):
            result = access.frontend_context('issuer', 'subject', TENANT)
        self.assertEqual(result['default_locale'], 'pt-PT')
        self.assertEqual(result['preferred_locale'], 'es-VE')
        self.assertIn('current_frontend_context', connection.run.call_args_list[1].args[0])
        self.assertEqual(connection.run.call_args.kwargs, {'actor': ACTOR, 'tenant': TENANT})

    def test_denied_membership_never_queries_preferences(self):
        connection = Mock()
        connection.run.side_effect = [None, access.AccessError(403, 'denied')]
        with patch.object(access, 'application_connection', self.connection(connection)), \
                patch.object(access, '_set_actor', return_value=ACTOR), \
                self.assertRaises(access.AccessError):
            access.frontend_context('issuer', 'subject', TENANT)
        self.assertEqual(connection.run.call_count, 2)
