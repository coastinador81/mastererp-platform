import json
import re
from typing import Any
from uuid import UUID

from tenant_security.http import HttpError
from tenant_onboarding.services.deployment_planning import build_deployment_intent


MODES = frozenset({"ADOPT_EXISTING", "CREATE_NEW"})
TARGET_KEYS = frozenset({"account_id", "region", "connection_ref", "stack_name"})


def _target(value: Any) -> dict[str, str]:
    if not isinstance(value, dict) or set(value) != TARGET_KEYS:
        raise HttpError(400, "Invalid deployment target", code="invalid_deployment_target")
    target = {key: str(value[key]).strip() for key in TARGET_KEYS}
    if (not re.fullmatch(r"[0-9]{12}", target["account_id"])
            or not re.fullmatch(r"[a-z]{2}(-gov)?-[a-z]+-[0-9]+", target["region"])
            or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{2,199}", target["connection_ref"])
            or not re.fullmatch(r"[A-Za-z][A-Za-z0-9-]{0,127}", target["stack_name"])):
        raise HttpError(400, "Invalid deployment target", code="invalid_deployment_target")
    return target


def prepare_run(conn, auth, tenant_id: UUID, payload: dict[str, Any]) -> dict[str, Any]:
    try:
        plan_id = UUID(str(payload["plan_id"]))
    except (KeyError, ValueError, TypeError, AttributeError):
        raise HttpError(400, "Invalid plan id", code="invalid_request") from None
    mode = str(payload.get("operation_mode", "")).strip()
    key = str(payload.get("idempotency_key", "")).strip()
    target = _target(payload.get("target"))
    if mode not in MODES or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{7,199}", key):
        raise HttpError(400, "Invalid deployment request", code="invalid_request")
    plan = conn.execute(
        """SELECT p.id,p.installation_id,p.manifest_sha256,p.status,p.manifest,
        i.status installation_status FROM plataforma.deployment_plans p
        JOIN plataforma.customer_installations i ON i.tenant_id=p.tenant_id AND i.id=p.installation_id
        WHERE p.tenant_id=%s AND p.id=%s FOR UPDATE OF p,i""",
        (tenant_id, plan_id),
    ).fetchone()
    if not plan:
        raise HttpError(404, "Plan not found", code="plan_not_found")
    if plan["status"] != "APPROVED" or plan["installation_status"] != "PLANNING":
        raise HttpError(409, "Plan is not ready for deployment", code="deployment_not_ready")
    intent = build_deployment_intent(
        plan["manifest"], plan["manifest_sha256"].strip(), mode, target
    )
    conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (str(plan_id),))
    existing = conn.execute(
        """SELECT id,plan_id,operation_mode,status,attempt,plan_sha256,receipt
        FROM plataforma.deployment_runs WHERE tenant_id=%s AND idempotency_key=%s""",
        (tenant_id, key),
    ).fetchone()
    if existing:
        if (existing["plan_id"] != plan_id or existing["operation_mode"] != mode
                or existing["plan_sha256"].strip() != plan["manifest_sha256"].strip()
                or existing["receipt"].get("target") != target):
            raise HttpError(409, "Idempotency key conflict", code="idempotency_conflict")
        if existing["receipt"].get("execution_intent") != intent:
            receipt = {**existing["receipt"], "execution_intent": intent}
            existing = conn.execute(
                """UPDATE plataforma.deployment_runs SET receipt=%s::jsonb WHERE id=%s
                RETURNING id,plan_id,operation_mode,status,attempt,plan_sha256,receipt""",
                (json.dumps(receipt), existing["id"]),
            ).fetchone()
        return {"deployment_run": existing, "idempotent": True}
    attempt = conn.execute(
        "SELECT COALESCE(max(attempt),0)+1 next_attempt FROM plataforma.deployment_runs WHERE plan_id=%s",
        (plan_id,),
    ).fetchone()["next_attempt"]
    receipt = {
        "schema_version": "deployment-receipt-v1",
        "operation_mode": mode,
        "plan_sha256": plan["manifest_sha256"].strip(),
        "target": target,
        "execution_intent": intent,
        "steps": [{"code": "REQUEST_VALIDATED", "status": "SUCCEEDED"}],
    }
    row = conn.execute(
        """INSERT INTO plataforma.deployment_runs(tenant_id,plan_id,attempt,status,operation_mode,
        idempotency_key,plan_sha256,requested_by,receipt) VALUES(%s,%s,%s,'QUEUED',%s,%s,%s,%s,%s::jsonb)
        RETURNING id,plan_id,operation_mode,status,attempt,plan_sha256,receipt""",
        (tenant_id, plan_id, attempt, mode, key, plan["manifest_sha256"], auth.user_id,
         json.dumps(receipt)),
    ).fetchone()
    conn.execute(
        """INSERT INTO auditoria.events(tenant_id,actor_user_id,module_code,entity_type,entity_id,
        action,correlation_id,metadata) VALUES(%s,%s,'1.1-tenant-onboarding','deployment_run',%s,
        'deployment.run.queued',NULLIF(current_setting('app.correlation_id',true),'')::uuid,%s::jsonb)""",
        (tenant_id, auth.user_id, row["id"], json.dumps({"mode": mode, "plan_sha256": receipt["plan_sha256"]})),
    )
    return {"deployment_run": row, "idempotent": False}
