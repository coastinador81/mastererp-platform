"""Server-owned adoption scope and browser response boundary."""
from contextlib import contextmanager
from types import SimpleNamespace
import json
import unittest
from unittest.mock import Mock, patch
from fastapi import FastAPI, HTTPException
from app import admin_control_plane as control

INSTALLATION = '370b61df-bb92-433f-b002-2a0b112d1584'
PLAN = 'fc421bfc-c736-4d72-b5f8-772d2bc30b07'
TENANT = '672a0493-5912-4a0d-8059-476f3289d631'


class ManagedAdoptionBoundaryTests(unittest.TestCase):
    def invoke(self, action='ATTEST', payload=None, owned=True, role='superadmin'):
        connection = Mock()
        connection.execute.return_value.fetchone.side_effect = [
            {'customer_id': 'customer', 'tenant_id': TENANT},
            {'installation_id': INSTALLATION} if owned else None]
        @contextmanager
        def connect():
            yield connection
        app = FastAPI()
        app.include_router(control.routes(SimpleNamespace(origin='https://test'), SimpleNamespace(connect=connect)))
        endpoint = next(r.endpoint for r in app.routes if r.path.endswith('/control-plane/managed-adoption'))
        response = {'managed_adoption': {'status': 'ATTESTED'}} if action == 'ATTEST' else {
            'deployment_run': {'id': INSTALLATION, 'plan_id': PLAN, 'status': 'PREPARED',
                'operation_mode': 'ADOPT_EXISTING', 'attempt': 1,
                'plan_sha256': 'a' * 64, 'receipt': {'internal': 'secret'}}}
        with patch.object(control, 'require_origin'), patch.object(control, 'require_admin',
                return_value={'id': INSTALLATION, 'role': role}), patch.object(control, 'audit'), \
                patch.object(control, '_remote') as remote:
            remote.side_effect = [{'plans': [{'id': PLAN, 'manifest_sha256': 'a' * 64}]}, response] if action == 'ATTEST' else [response]
            try:
                result = endpoint('customer', control.ManagedAdoptionBody(installationId=INSTALLATION,
                    action=action, payload=payload if payload is not None else {'plan_id': PLAN, 'receipt': {}}), Mock())
                return 200, result, remote.call_args_list
            except HTTPException as error:
                return error.status_code, error.detail, remote.call_args_list

    def test_scope_hash_are_injected_from_persisted_plan(self):
        status, _, calls = self.invoke()
        self.assertEqual(status, 200)
        receipt = calls[-1].args[-1]['receipt']
        self.assertEqual(receipt['tenant_id'], TENANT)
        self.assertEqual(receipt['installation_id'], INSTALLATION)
        self.assertEqual(receipt['plan_sha256'], 'a' * 64)

    def test_browser_scope_override_is_rejected(self):
        for key in ('tenant_id', 'installation_id', 'plan_sha256'):
            status, _, calls = self.invoke(payload={'plan_id': PLAN, 'receipt': {key: 'untrusted'}})
            self.assertEqual(status, 400)
            self.assertEqual(calls, [])

    def test_foreign_installation_and_missing_permission_never_call_remote(self):
        for kwargs, expected in [({'owned': False}, 404), ({'role': 'soporte'}, 403)]:
            status, _, calls = self.invoke(**kwargs)
            self.assertEqual(status, expected)
            self.assertEqual(calls, [])

    def test_internal_run_evidence_is_not_returned_to_browser(self):
        status, result, _ = self.invoke('PREPARE', {'plan_id': PLAN})
        self.assertEqual(status, 200)
        self.assertNotIn('a' * 64, json.dumps(result))
        self.assertNotIn('internal', json.dumps(result))


if __name__ == '__main__':
    unittest.main()
