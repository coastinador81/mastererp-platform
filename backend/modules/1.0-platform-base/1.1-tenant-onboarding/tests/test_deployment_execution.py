import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from tenant_security.http import HttpError
from tenant_onboarding.services.deployment_execution import prepare_run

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
