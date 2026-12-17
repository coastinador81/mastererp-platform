from contextlib import contextmanager
import json
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from fastapi import FastAPI, HTTPException
from app import admin_control_plane as control
from app.admin_installation_plans import build_plan_payload


INSTALLATION = '00000000-0000-4000-8000-000000000001'
ASSESSMENT = '00000000-0000-4000-8000-000000000002'
COMPANY = '00000000-0000-4000-8000-000000000003'
BODY = {'installationId': INSTALLATION, 'assessmentId': ASSESSMENT,
        'planVersion': 1, 'resourceSetRef': 'existing-standard-table', 'isolation': 'DEDICATED'}


def remote():
    return {'installation': {'id': INSTALLATION, 'installation_ref': 'customer-dev',
        'environment': 'DEV', 'region': 'us-west-1', 'foundation_version': '1', 'source_release': 'dev'},
        'assessments': [{'id': ASSESSMENT, 'company_id': COMPANY, 'status': 'APPROVED',
                         'recommended_profile': 'STANDARD_SERVERLESS'}]}


class PlanTests(unittest.TestCase):
    def test_manifest_uses_persisted_identity_versions_and_profile(self):
        payload = build_plan_payload(remote(), COMPANY, control.CreatePlanBody(**BODY),
                                     [{'module_code': 'erp.catalog', 'contract_version': 2}])
        json.dumps(payload)
        self.assertEqual(payload['manifest']['companies'][0]['ref'], COMPANY)
        self.assertEqual(payload['manifest']['companies'][0]['entitlements'], ['erp.catalog@2'])
        self.assertEqual(payload['manifest']['installation']['foundation_version'], '1')
        self.assertEqual(payload['manifest']['resource_sets'][0]['profile'], 'STANDARD_SERVERLESS')

    def test_wrong_company_or_unapproved_assessment_is_rejected(self):
        for changes in ({'company_id': INSTALLATION}, {'status': 'REVIEW_REQUIRED'}):
            state = remote()
            state['assessments'][0].update(changes)
            with self.assertRaises(HTTPException) as error:
                build_plan_payload(state, COMPANY, control.CreatePlanBody(**BODY), [])
            self.assertEqual(error.exception.status_code, 409)

    def test_incomplete_installation_does_not_get_invented_versions(self):
        state = remote()
        del state['installation']['source_release']
        with self.assertRaises(HTTPException):
            build_plan_payload(state, COMPANY, control.CreatePlanBody(**BODY), [])

    def test_browser_cannot_supply_profile_or_manifest(self):
        for key in ('profile', 'manifest', 'planSha256'):
            with self.assertRaises(ValueError):
                control.CreatePlanBody(**BODY, **{key: 'untrusted'})

    def call_route(self, *, owned=True, role='superadmin'):
        connection = Mock()
        binding = {'customer_id': 'customer', 'company_id': COMPANY, 'tenant_id': ASSESSMENT}
        connection.execute.return_value.fetchone.side_effect = [binding,
            {'installation_id': INSTALLATION} if owned else None]
        connection.execute.return_value.fetchall.return_value = [
            {'module_code': 'erp.catalog', 'contract_version': 1}]
        @contextmanager
        def connect():
            yield connection
        application = FastAPI()
        application.include_router(control.routes(SimpleNamespace(origin='https://test'),
                                                  SimpleNamespace(connect=connect)))
        with patch.object(control, 'require_admin', return_value={'id': ASSESSMENT, 'role': role}), \
             patch.object(control, 'require_origin'), patch.object(control, 'audit'), \
             patch.object(control, '_remote') as request:
            request.side_effect = [remote(), {'plan': {'id': INSTALLATION, 'plan_version': 1,
                'version': 1, 'status': 'AWAITING_APPROVAL', 'manifest_sha256': 'a' * 64}}]
            endpoint = next(route.endpoint for route in application.routes
                if route.path == '/api/admin/customers/{customer_id}/control-plane/plans')
            try:
                result = endpoint('customer', control.CreatePlanBody(**BODY), Mock())
                status = 200
            except HTTPException as error:
                result, status = error.detail, error.status_code
            return result, status, request.call_args_list

    def test_route_creates_pending_plan_without_approval_or_exposing_hash(self):
        result, status, calls = self.call_route()
        self.assertEqual(status, 200)
        self.assertEqual(result['plan']['status'], 'AWAITING_APPROVAL')
        self.assertNotIn('a' * 64, json.dumps(result))
        self.assertEqual([(call.args[0], call.args[1]) for call in calls], [
            ('GET', '/v1/installations/' + INSTALLATION),
            ('POST', '/v1/installations/' + INSTALLATION + '/plans')])

    def test_foreign_installation_is_rejected_before_remote_call(self):
        _, status, calls = self.call_route(owned=False)
        self.assertEqual(status, 404)
        self.assertEqual(calls, [])

    def test_admin_capability_is_required(self):
        _, status, calls = self.call_route(role='soporte')
        self.assertEqual(status, 403)
        self.assertEqual(calls, [])


if __name__ == '__main__':
    unittest.main()
