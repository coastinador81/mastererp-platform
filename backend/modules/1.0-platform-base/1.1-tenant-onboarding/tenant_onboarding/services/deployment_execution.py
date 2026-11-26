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


def supersede_plan(conn, auth, tenant_id: UUID, payload: dict[str, Any]) -> dict[str, Any]:
    try:
        plan_id = UUID(str(payload["plan_id"]))
    except (KeyError, ValueError, TypeError, AttributeError):
        raise HttpError(400, "Invalid plan id", code="invalid_request") from None
    version = payload.get("version")
    reason = str(payload.get("reason", "")).strip()
    if type(version) is not int or version < 1 or not 3 <= len(reason) <= 1000:
        raise HttpError(400, "Invalid supersession request", code="invalid_request")
    plan = conn.execute(
        """SELECT id,installation_id,manifest,status,version FROM plataforma.deployment_plans
        WHERE tenant_id=%s AND id=%s FOR UPDATE""",
        (tenant_id, plan_id),
    ).fetchone()
    if not plan:
        raise HttpError(404, "Plan not found", code="plan_not_found")
    if plan["status"] == "SUPERSEDED":
        return {"plan": plan, "idempotent": True}
    if plan["status"] != "APPROVED" or plan["version"] != version:
        raise HttpError(409, "Plan version or state conflict", code="plan_conflict")
    runs = conn.execute(
        "SELECT id,status FROM plataforma.deployment_runs WHERE tenant_id=%s AND plan_id=%s FOR UPDATE",
        (tenant_id, plan_id),
    ).fetchall()
    if any(run["status"] != "QUEUED" for run in runs):
        raise HttpError(409, "Only queued runs can be superseded", code="deployment_run_conflict")
    company_ids = [UUID(company["ref"]) for company in plan["manifest"]["companies"]]
    resource_refs = [item["ref"] for item in plan["manifest"]["resource_sets"]]
    candidates = conn.execute(
        """SELECT b.id,b.company_id,b.status,b.resource_set_id,r.resource_ref
        FROM plataforma.company_resource_bindings b
        JOIN plataforma.resource_sets r ON r.id=b.resource_set_id AND r.tenant_id=b.tenant_id
        WHERE b.tenant_id=%s AND b.installation_id=%s FOR UPDATE OF b,r""",
        (tenant_id, plan["installation_id"]),
    ).fetchall()
    bindings = [binding for binding in candidates
                if binding["company_id"] in company_ids and binding["resource_ref"] in resource_refs]
    if any(binding["status"] != "PLANNED" for binding in bindings):
        raise HttpError(409, "Only planned bindings can be superseded", code="binding_conflict")
    conn.execute(
        """UPDATE plataforma.deployment_runs SET status='SUPERSEDED',error_code='plan_superseded',
        receipt=jsonb_set(receipt,'{steps}',COALESCE(receipt->'steps','[]'::jsonb) || %s::jsonb)
        WHERE tenant_id=%s AND plan_id=%s AND status='QUEUED'""",
        (json.dumps([{"code": "PLAN_SUPERSEDED", "status": "SUCCEEDED", "reason": reason}]),
         tenant_id, plan_id),
    )
    resource_ids = [binding["resource_set_id"] for binding in bindings]
    if bindings:
        for binding in bindings:
            conn.execute(
                """UPDATE plataforma.company_resource_bindings SET status='SUPERSEDED',ended_at=now(),version=version+1
                WHERE tenant_id=%s AND id=%s AND status='PLANNED'""",
                (tenant_id, binding["id"]),
            )
    if resource_ids:
        for resource_id in set(resource_ids):
            conn.execute(
                """UPDATE plataforma.resource_sets SET status='DECOMMISSIONED',version=version+1
                WHERE tenant_id=%s AND id=%s AND status='PLANNED'""",
                (tenant_id, resource_id),
            )
    updated = conn.execute(
        """UPDATE plataforma.deployment_plans SET status='SUPERSEDED',version=version+1
        WHERE tenant_id=%s AND id=%s AND status='APPROVED' AND version=%s
        RETURNING id,installation_id,manifest_sha256,status,version""",
        (tenant_id, plan_id, version),
    ).fetchone()
    if not updated:
        raise HttpError(409, "Plan version or state conflict", code="plan_conflict")
    conn.execute(
        """UPDATE plataforma.customer_installations SET status='ACTION_REQUIRED',version=version+1
        WHERE tenant_id=%s AND id=%s""",
        (tenant_id, plan["installation_id"]),
    )
    conn.execute(
        """INSERT INTO auditoria.events(tenant_id,actor_user_id,module_code,entity_type,entity_id,
        action,correlation_id,metadata) VALUES(%s,%s,'1.1-tenant-onboarding','deployment_plan',%s,
        'deployment.plan.superseded',NULLIF(current_setting('app.correlation_id',true),'')::uuid,%s::jsonb)""",
        (tenant_id, auth.user_id, plan_id, json.dumps({"reason": reason, "previous_version": version})),
    )
    return {"plan": updated, "idempotent": False}
