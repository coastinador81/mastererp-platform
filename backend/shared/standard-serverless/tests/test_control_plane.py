from unittest import TestCase
from unittest.mock import Mock
from uuid import uuid4
from standard_serverless.control_plane import ControlPlane
from tenant_security.http import HttpError


class ControlPlaneTests(TestCase):
    def setUp(self):
        self.actor, self.tenant, self.company = [str(uuid4()) for _ in range(3)]
        self.connection = Mock()
        self.plane = ControlPlane(self.connection, self.actor, self.tenant, self.company)

    def test_canonical_permission_is_strict_and_scope_cannot_be_replaced(self):
        self.connection.execute.return_value.fetchone.return_value = {'allowed': True}
        self.assertTrue(self.plane.permission(self.actor, self.tenant, self.company, 'erp.operations', 'orders.read', None))
        self.assertFalse(self.plane.permission(str(uuid4()), self.tenant, self.company, 'erp.operations', 'orders.read', None))
        self.connection.execute.return_value.fetchone.return_value = {'allowed': 1}
        self.assertFalse(self.plane.permission(self.actor, self.tenant, self.company, 'erp.operations', 'orders.read', None))

    def test_finance_unknown_is_not_interpreted_as_not_contracted(self):
        for value in [True, False]:
            self.connection.execute.return_value.fetchone.return_value = {'enabled': value}
            self.assertIs(self.plane.finance(self.tenant, self.company), value)
        self.connection.execute.return_value.fetchone.return_value = {'enabled': None}
        with self.assertRaises(HttpError): self.plane.finance(self.tenant, self.company)
        with self.assertRaises(PermissionError): self.plane.finance(self.tenant, str(uuid4()))

    def test_names_follow_control_plane_visibility_without_using_snapshot_labels(self):
        other = str(uuid4())
        self.connection.execute.return_value.fetchall.return_value = [{'id': self.actor, 'display_name': 'Canonical name'}]
        self.assertEqual(self.plane.names(self.tenant, [self.actor, other]), {self.actor: 'Canonical name', other: None})
        with self.assertRaises(PermissionError): self.plane.names(str(uuid4()), [self.actor])

    def test_identity_array_is_text_even_when_lists_are_adapted_as_jsonb(self):
        self.connection.execute.return_value.fetchall.return_value = []
        self.plane.names(self.tenant, [self.actor])
        query, values = self.connection.execute.call_args.args
        self.assertIn('%s::uuid[]', query)
        self.assertEqual(values, ('{' + self.actor + '}',))
        self.connection.reset_mock()
        self.assertEqual(self.plane.names(self.tenant, []), {})
        self.connection.execute.assert_not_called()
        with self.assertRaises(ValueError):
            self.plane.names(self.tenant, ['malformed,uuid}'])
        self.connection.execute.assert_not_called()
