import copy
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from uuid import UUID, uuid4

import pytest
from tenant_security.http import HttpError
from tenant_onboarding.services.managed_adoption import dispatch, validate_receipt, REPOSITORIES, EVIDENCE

TENANT, INSTALLATION, PLAN, RUN = [uuid4() for _ in range(4)]
ENV = {'MANAGED_SERVICE_ACCOUNT_ID': '277352717693', 'AWS_REGION': 'us-west-1',
       'MANAGED_SERVICE_REF': 'mastererp-dev', 'MANAGED_SERVICE_GITHUB_OWNER': 'eticayservicios'}


def receipt():
    return {'schema_version': 'managed-standard-adoption-v1', 'tenant_id': str(TENANT),
        'installation_id': str(INSTALLATION), 'plan_sha256': 'a' * 64, 'account_id': ENV['MANAGED_SERVICE_ACCOUNT_ID'],
        'region': 'us-west-1', 'service_ref': 'mastererp-dev',
        'repositories': [{'type': kind, 'owner': 'eticayservicios', 'name': name, 'commit': 'b' * 40,
            'receipt_ref': f'https://github.com/eticayservicios/{name}/commit/' + 'b' * 40} for kind, name in REPOSITORIES.items()],
        'evidence': {kind: {'status': 'PASSED', 'sha256': 'c' * 64, 'receipt_ref': 'test-fixture'} for kind in EVIDENCE},
        'adoption': {'inventory_sha256': 'd' * 64, 'comparison_sha256': 'e' * 64}}


@patch.dict('os.environ', ENV)
def test_receipt_is_scoped_to_existing_shared_service_and_all_evidence_required():
    assert validate_receipt(receipt(), TENANT, INSTALLATION) == receipt()
    for key, value in [('tenant_id', str(uuid4())), ('account_id', '000000000000'),
                       ('service_ref', 'other-service')]:
        body = receipt()
        body[key] = value
        with pytest.raises(HttpError):
            validate_receipt(body, TENANT, INSTALLATION)
    body = receipt()
    body['evidence']['ACCESS']['status'] = 'PENDING'
    with pytest.raises(HttpError):
        validate_receipt(body, TENANT, INSTALLATION)
    body = receipt()
    body['repositories'][0]['name'] = 'repo-for-one-customer'
    with pytest.raises(HttpError):
        validate_receipt(body, TENANT, INSTALLATION)


def test_jwt_or_extra_action_does_not_mutate_database():
    conn = MagicMock()
    with pytest.raises(HttpError):
        dispatch(conn, SimpleNamespace(claims={}), TENANT, INSTALLATION, {'action': 'ATTEST'})
    with pytest.raises(HttpError):
        dispatch(conn, SimpleNamespace(claims={'auth_type': 'AWS_IAM'}), TENANT, INSTALLATION,
                 {'action': 'ACTIVATE_ANYWAY'})
    conn.execute.assert_not_called()


@patch.dict('os.environ', ENV)
def test_recording_receipt_never_completes_or_approves_plan():
    conn = MagicMock()
    conn.execute.return_value.fetchone.return_value = {'value': {'status': 'ATTESTED'}}
    auth = SimpleNamespace(user_id=uuid4(), claims={'auth_type': 'AWS_IAM'})
    result = dispatch(conn, auth, TENANT, INSTALLATION,
                      {'action': 'ATTEST', 'plan_id': str(PLAN), 'receipt': receipt()})
    assert result['managed_adoption']['status'] == 'ATTESTED'
    statements = ' '.join(call.args[0] for call in conn.execute.call_args_list)
    assert 'standard_managed_adoption_attest' in statements
    assert 'UPDATE' not in statements


def test_prepare_and_complete_require_owned_standard_plan_and_matching_receipts():
    conn = MagicMock()
    auth = SimpleNamespace(user_id=uuid4(), claims={'auth_type': 'AWS_IAM'})
    conn.execute.return_value.fetchone.return_value = None
    with pytest.raises(HttpError):
        dispatch(conn, auth, TENANT, INSTALLATION,
                 {'action': 'PREPARE', 'plan_id': str(PLAN), 'idempotency_key': 'prepare-once', 'target': {}})
    conn.execute.return_value.fetchone.side_effect = [{'id': RUN}, {'receipt': receipt()}]
    with patch('tenant_onboarding.services.managed_adoption.complete_adoption') as complete:
        with pytest.raises(HttpError):
            dispatch(conn, auth, TENANT, INSTALLATION,
                     {'action': 'COMPLETE', 'run_id': str(RUN), 'evidence': {'inventory_sha256': 'f' * 64}, 'decision': {}})
        complete.assert_not_called()
