import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from tenant_security.http import HttpError
from tenant_onboarding.services.deployment_execution import prepare_run, supersede_plan

from test_deployment_control import Result


FIXTURES = Path(__file__).parent / "fixtures"


def request(plan_id, mode="ADOPT_EXISTING", key="tumandaito-adopt-001"):
    return {"plan_id": str(plan_id), "operation_mode": mode, "idempotency_key": key,
            "target": {"account_id": "277352717693", "region": "us-west-1",
                       "connection_ref": "nexus:aws:mastererp-dev",
                       "stack_name": "mastererp-dev-adoption"}}


def test_prepare_run_queues_approved_hash_without_executing_infrastructure():
    tenant, plan_id, installation, actor, run_id = (uuid4() for _ in range(5))
    digest = "a" * 64
    conn = MagicMock()
    conn.execute.side_effect = [
        Result({"id": plan_id, "installation_id": installation, "manifest_sha256": digest,
                "status": "APPROVED",
                "manifest": json.loads((FIXTURES / "tumandaito-relational-installation.json").read_text()),
                "installation_status": "PLANNING"}),
        Result(), Result(), Result({"next_attempt": 1}),
        Result({"id": run_id, "plan_id": plan_id, "operation_mode": "ADOPT_EXISTING",
                "status": "QUEUED", "attempt": 1, "plan_sha256": digest,
                "receipt": {"target": request(plan_id)["target"]}}), Result(),
    ]
    result = prepare_run(conn, SimpleNamespace(user_id=actor), tenant, request(plan_id))
    assert result["idempotent"] is False
    assert result["deployment_run"]["status"] == "QUEUED"
    statements = " ".join(call.args[0] for call in conn.execute.call_args_list)
    assert "cloudformation" not in statements.lower() and "PROVISIONING" not in statements
    inserted_receipt = json.loads(conn.execute.call_args_list[4].args[1][-1])
    assert inserted_receipt["execution_intent"]["schema_version"] == "deployment-intent-v1"
    assert inserted_receipt["execution_intent"]["plan_sha256"] == digest


def test_prepare_run_rejects_secret_shaped_or_extra_target_fields():
    payload = request(uuid4())
    payload["target"]["role_arn"] = "secret-or-runtime-connection-detail"
    with pytest.raises(HttpError) as failure:
        prepare_run(MagicMock(), SimpleNamespace(user_id=uuid4()), uuid4(), payload)
    assert failure.value.code == "invalid_deployment_target"


def test_supersede_plan_only_retires_queued_and_planned_records():
    tenant, plan_id, installation, actor, run_id, binding_id, resource_id = (uuid4() for _ in range(7))
    company_id = uuid4()
    value = json.loads((FIXTURES / "tumandaito-relational-installation.json").read_text())
    value["companies"][0]["ref"] = str(company_id)
    conn = MagicMock()
    conn.execute.side_effect = [
        Result({"id": plan_id, "installation_id": installation, "manifest": value,
                "status": "APPROVED", "version": 2}),
        Result(rows=[{"id": run_id, "status": "QUEUED"}]),
        Result(rows=[{"id": binding_id, "status": "PLANNED", "resource_set_id": resource_id}]),
        Result(), Result(), Result(),
        Result({"id": plan_id, "installation_id": installation, "manifest_sha256": "a" * 64,
                "status": "SUPERSEDED", "version": 3}),
        Result(), Result(),
    ]
    result = supersede_plan(conn, SimpleNamespace(user_id=actor), tenant,
                            {"plan_id": str(plan_id), "version": 2,
                             "reason": "Replace dedicated isolation with the observed pooled topology"})
    assert result["plan"]["status"] == "SUPERSEDED"
    statements = " ".join(call.args[0] for call in conn.execute.call_args_list)
    assert "status='SUPERSEDED'" in statements
    assert "status='DECOMMISSIONED'" in statements
    assert "ANY(%s::uuid[])" in statements and "ANY(%s::text[])" in statements
    assert all(isinstance(value, str) for value in conn.execute.call_args_list[2].args[1][2])
    assert "cloudformation" not in statements.lower()


def test_supersede_plan_rejects_a_started_run():
    tenant, plan_id, installation = uuid4(), uuid4(), uuid4()
    conn = MagicMock()
    conn.execute.side_effect = [
        Result({"id": plan_id, "installation_id": installation, "manifest": {},
                "status": "APPROVED", "version": 2}),
        Result(rows=[{"id": uuid4(), "status": "PROVISIONING"}]),
    ]
    with pytest.raises(HttpError) as failure:
        supersede_plan(conn, SimpleNamespace(user_id=uuid4()), tenant,
                       {"plan_id": str(plan_id), "version": 2, "reason": "Topology correction"})
    assert failure.value.code == "deployment_run_conflict"
