import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from uuid import UUID, uuid4

import pytest

from tenant_security.http import HttpError
from tenant_onboarding.handlers import deployment_routes
from tenant_onboarding.services import deployments
from tenant_onboarding.services.installation_manifest import manifest_sha256


FIXTURES = Path(__file__).with_name("fixtures")


class Result:
    def __init__(self, row=None, rows=None):
        self.row = row
        self.rows = rows or []

    def fetchone(self):
        return self.row

    def fetchall(self):
        return self.rows


def manifest():
    return json.loads((FIXTURES / "portugal-standard-installation.json").read_text())


def auth():
    return SimpleNamespace(user_id=uuid4())


def test_create_plan_uses_canonical_hash_and_waits_for_approval():
    tenant, installation, assessment = uuid4(), uuid4(), uuid4()
    value = manifest()
    company_id = uuid4()
    value["companies"][0]["ref"] = str(company_id)
    expected = manifest_sha256(value)
    conn = MagicMock()
    conn.execute.side_effect = [
        Result({"installation_ref": "pilot-portugal"}),
        Result({"company_id": company_id, "recommended_profile": "STANDARD_SERVERLESS", "status": "APPROVED"}),
        Result({"id": uuid4(), "assessment_id": assessment, "plan_version": 1,
                "manifest_sha256": expected, "status": "AWAITING_APPROVAL", "version": 1}),
        Result({"id": installation, "status": "AWAITING_APPROVAL", "version": 2, "manifest_sha256": expected}),
        Result(),
    ]
    result = deployments.create_plan(conn, auth(), tenant, installation,
                                     {"assessment_id": str(assessment), "plan_version": 1, "manifest": value})
    assert result["plan"]["manifest_sha256"] == expected
    assert result["plan"]["status"] == "AWAITING_APPROVAL"
    assert result["idempotent"] is False


def test_idempotent_approved_plan_reconciles_installation_without_provisioning():
    plan_id, tenant, installation = uuid4(), uuid4(), uuid4()
    digest = "a" * 64
    conn = MagicMock()
    conn.execute.side_effect = [
        Result({"id": plan_id, "installation_id": installation, "manifest": manifest(),
                "manifest_sha256": digest, "status": "APPROVED", "version": 2}),
        Result({"id": installation, "status": "PLANNING", "version": 2, "manifest_sha256": digest}),
    ]
    result = deployments.decide_plan(conn, auth(), tenant, plan_id,
        {"plan_sha256": digest, "decision": "APPROVED", "reason": "Reconcile approved plan"})
    assert result["idempotent"] is True
    update = conn.execute.call_args_list[1].args[0]
    assert "customer_installations" in update and "PROVISIONING" not in update
    assert update.count("::char(64)") == 3


def test_installation_detail_exposes_plans_and_deployment_runs():
    tenant, installation, plan_id, run_id = (uuid4() for _ in range(4))
    conn = MagicMock()
    conn.execute.side_effect = [
        Result({"id": installation, "status": "PLANNING"}), Result(rows=[]), Result(rows=[]), Result(rows=[]),
        Result(rows=[{"id": plan_id, "status": "APPROVED"}]),
        Result(rows=[{"id": run_id, "plan_id": plan_id, "status": "QUEUED"}]),
        Result(rows=[{"connection_type": "AWS", "status": "VERIFIED"}]),
        Result(rows=[{"repository_type": "PLATFORM", "status": "READY"}]),
        Result(rows=[{"evidence_type": "FUNCTIONAL", "status": "PASSED"}]),
        Result({"value": {"ready": False, "missing_connections": ["GITHUB"]}}), Result(),
    ]
    result = deployments.get_installation(conn, auth(), tenant, installation)
    assert result["plans"][0]["status"] == "APPROVED"
    assert result["deployment_runs"][0]["status"] == "QUEUED"
    assert result["connections"][0]["connection_type"] == "AWS"
    assert result["readiness"]["missing_connections"] == ["GITHUB"]


def test_create_plan_rejects_sensitive_manifest_before_database_access():
    value = manifest()
    value["secret"] = "forbidden"
    conn = MagicMock()
    with pytest.raises(HttpError) as failure:
        deployments.create_plan(conn, auth(), uuid4(), uuid4(),
                                {"assessment_id": str(uuid4()), "plan_version": 1, "manifest": value})
    assert failure.value.code == "invalid_manifest"
    conn.execute.assert_not_called()


def test_plan_decision_rejects_a_different_hash_before_mutation():
    plan_id, tenant = uuid4(), uuid4()
    conn = MagicMock()
    conn.execute.return_value = Result({"id": plan_id, "installation_id": uuid4(), "manifest": manifest(),
                                        "manifest_sha256": "a" * 64, "status": "AWAITING_APPROVAL", "version": 1})
    with pytest.raises(HttpError) as failure:
        deployments.decide_plan(conn, auth(), tenant, plan_id,
                                {"plan_sha256": "b" * 64, "decision": "APPROVED", "reason": "Reviewed"})
    assert failure.value.code == "plan_hash_mismatch"
    assert conn.execute.call_count == 1


def test_assessment_decision_requires_optimistic_version():
    with pytest.raises(HttpError) as failure:
        deployments.decide_assessment(MagicMock(), auth(), uuid4(), uuid4(),
                                      {"decision": "APPROVED", "reason": "Reviewed", "version": 0})
    assert failure.value.status == 400


def test_deployment_routes_require_tenant_context():
    with pytest.raises(HttpError) as failure:
        deployment_routes.dispatch(MagicMock(), auth(), None, "POST", "/v1/installations", {})
    assert failure.value.code == "tenant_context_required"


@patch("tenant_onboarding.handlers.deployment_routes.deployments.create_installation")
def test_installation_route_delegates_to_domain_service(create):
    create.return_value = {"installation": {"id": str(uuid4())}}
    tenant = str(uuid4())
    result, status = deployment_routes.dispatch(MagicMock(), auth(), tenant, "POST", "/v1/installations",
                                                {"installation_ref": "pilot"})
    assert status == 201
    assert result["installation"]
    assert create.call_args.args[2] == UUID(tenant)
