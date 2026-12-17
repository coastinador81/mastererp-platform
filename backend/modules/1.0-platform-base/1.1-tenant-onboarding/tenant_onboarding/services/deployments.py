"""Installation planning and server-verified activation readiness."""

import json
from typing import Any
from uuid import UUID

from tenant_security.http import HttpError
from tenant_onboarding.services.installation_manifest import (
    ManifestValidationError,
    manifest_sha256,
    validate_installation_manifest,
)


PROFILES = frozenset({"STANDARD_SERVERLESS", "SCALE_RELATIONAL"})


def _uuid(value: Any, field: str) -> UUID:
    try:
        return UUID(str(value))
    except (ValueError, TypeError, AttributeError):
        raise HttpError(400, f"Invalid {field}", code="invalid_request") from None


def _text(payload: dict[str, Any], field: str, limit: int) -> str:
    value = str(payload.get(field, "")).strip()
    if not value or len(value) > limit:
        raise HttpError(400, f"Invalid {field}", code="invalid_request")
    return value


def _audit(conn, auth, tenant_id, entity_type, entity_id, action, metadata=None):
    detail = dict(metadata or {})
    delegated_admin = getattr(auth, "claims", {}).get("delegated_admin_id")
    if delegated_admin:
        detail["delegated_admin_id"] = delegated_admin
        detail["authentication"] = "AWS_IAM"
    conn.execute(
        """INSERT INTO auditoria.events(tenant_id,actor_user_id,module_code,entity_type,
        entity_id,action,correlation_id,metadata) VALUES(%s,%s,'1.1-tenant-onboarding',
        %s,%s,%s,NULLIF(current_setting('app.correlation_id',true),'')::uuid,%s::jsonb)""",
        (tenant_id, auth.user_id, entity_type, entity_id, action, json.dumps(detail)),
    )


def _installation_state(conn, tenant_id, installation_id, status, manifest_sha256=None):
    return conn.execute(
        """UPDATE plataforma.customer_installations SET status=%s,
        manifest_sha256=COALESCE(%s::char(64),manifest_sha256),version=version+1
        WHERE tenant_id=%s AND id=%s AND (status<>%s OR (%s::char(64) IS NOT NULL AND
        manifest_sha256 IS DISTINCT FROM %s::char(64))) RETURNING id,status,version,manifest_sha256""",
        (status, manifest_sha256, tenant_id, installation_id, status, manifest_sha256, manifest_sha256),
    ).fetchone()


def create_installation(conn, auth, tenant_id: UUID, payload: dict[str, Any]) -> dict[str, Any]:
    reference = _text(payload, "installation_ref", 100)
    environment = _text(payload, "environment", 20)
    region = _text(payload, "region", 40)
    foundation = _text(payload, "foundation_version", 50)
    release = _text(payload, "source_release", 100)
    if environment not in {"DEV", "STAGING", "PRODUCTION"}:
        raise HttpError(400, "Invalid environment", code="invalid_request")
    row = conn.execute(
        """INSERT INTO plataforma.customer_installations(tenant_id,installation_ref,
        environment,region,foundation_version,source_release) VALUES(%s,%s,%s,%s,%s,%s)
        ON CONFLICT(tenant_id,installation_ref) DO NOTHING
        RETURNING id,tenant_id,installation_ref,environment,region,foundation_version,
        source_release,status,version""",
        (tenant_id, reference, environment, region, foundation, release),
    ).fetchone()
    if not row:
        row = conn.execute(
            """SELECT id,tenant_id,installation_ref,environment,region,foundation_version,
            source_release,status,version FROM plataforma.customer_installations
            WHERE tenant_id=%s AND installation_ref=%s""",
            (tenant_id, reference),
        ).fetchone()
        expected = (environment, region, foundation, release)
        actual = tuple(row[key] for key in ("environment", "region", "foundation_version", "source_release"))
        if actual != expected:
            raise HttpError(409, "Installation reference conflict", code="installation_conflict")
        return {"installation": row, "idempotent": True}
    _audit(conn, auth, tenant_id, "customer_installation", row["id"], "installation.created")
    return {"installation": row, "idempotent": False}


def get_installation(conn, auth, tenant_id: UUID, installation_id: UUID) -> dict[str, Any]:
    installation = conn.execute(
        """SELECT id,tenant_id,installation_ref,environment,region,foundation_version,
        source_release,status,manifest_sha256,version,created_at,updated_at
        FROM plataforma.customer_installations WHERE tenant_id=%s AND id=%s""",
        (tenant_id, installation_id),
    ).fetchone()
    if not installation:
        raise HttpError(404, "Installation not found", code="installation_not_found")
    resource_sets = conn.execute(
        """SELECT id,resource_ref,profile,isolation,contract_version,status,version
        FROM plataforma.resource_sets WHERE tenant_id=%s AND installation_id=%s ORDER BY resource_ref""",
        (tenant_id, installation_id),
    ).fetchall()
    bindings = conn.execute(
        """SELECT id,company_id,resource_set_id,status,version,activated_at,ended_at
        FROM plataforma.company_resource_bindings WHERE tenant_id=%s AND installation_id=%s
        ORDER BY created_at""",
        (tenant_id, installation_id),
    ).fetchall()
    assessments = conn.execute(
        """SELECT id,company_id,answers,recommended_profile,status,version,created_at,updated_at
        FROM plataforma.capacity_assessments WHERE tenant_id=%s AND installation_id=%s
        ORDER BY created_at DESC""",
        (tenant_id, installation_id),
    ).fetchall()
    plans = conn.execute(
        """SELECT id,assessment_id,plan_version,manifest_sha256,status,version,created_at,
        manifest->'resource_sets'->0->>'profile' AS profile
        FROM plataforma.deployment_plans WHERE tenant_id=%s AND installation_id=%s
        ORDER BY plan_version DESC""",
        (tenant_id, installation_id),
    ).fetchall()
    runs = conn.execute(
        """SELECT r.id,r.plan_id,r.attempt,r.status,r.operation_mode,r.plan_sha256,
        r.receipt,r.error_code,r.started_at,r.finished_at,r.created_at,r.updated_at
        FROM plataforma.deployment_runs r JOIN plataforma.deployment_plans p ON p.id=r.plan_id
        WHERE r.tenant_id=%s AND p.installation_id=%s ORDER BY r.created_at DESC""",
        (tenant_id, installation_id),
    ).fetchall()
    connections = conn.execute(
        """SELECT connection_type,status,aws_account_id,aws_region,github_owner,verified_at
        FROM plataforma.installation_connections WHERE tenant_id=%s AND installation_id=%s
        ORDER BY connection_type""", (tenant_id, installation_id),
    ).fetchall()
    repositories = conn.execute(
        """SELECT repository_type,github_owner,repository_name,default_branch,status,release_ref,
        workflow_verified_at FROM plataforma.installation_repositories WHERE tenant_id=%s
        AND installation_id=%s ORDER BY repository_type""", (tenant_id, installation_id),
    ).fetchall()
    evidence = conn.execute(
        """SELECT evidence_type,status,receipt_ref,checked_at FROM plataforma.installation_validation_evidence
        WHERE tenant_id=%s AND installation_id=%s ORDER BY evidence_type""", (tenant_id, installation_id),
    ).fetchall()
    readiness = conn.execute(
        "SELECT plataforma.installation_activation_readiness(%s) AS value", (installation_id,),
    ).fetchone()["value"]
    managed = conn.execute('''SELECT status,plan_id,version,attested_at FROM plataforma.standard_managed_adoptions
        WHERE tenant_id=%s AND installation_id=%s''', (tenant_id, installation_id)).fetchone()
    return {"installation": installation, "resource_sets": resource_sets, "bindings": bindings,
            "assessments": assessments,
            "plans": plans, "deployment_runs": runs, "connections": connections,
            "repositories": repositories, "validation_evidence": evidence, "readiness": readiness,
            "managed_adoption": managed}


def create_assessment(conn, auth, tenant_id: UUID, installation_id: UUID, payload: dict[str, Any]) -> dict[str, Any]:
    assessment_id = _uuid(payload.get("assessment_id"), "assessment_id")
    company_id = _uuid(payload.get("company_id"), "company_id")
    answers = payload.get("answers")
    recommendation = payload.get("recommended_profile")
    if not isinstance(answers, dict) or recommendation not in PROFILES | {None}:
        raise HttpError(400, "Invalid assessment", code="invalid_request")
    status = "REVIEW_REQUIRED" if recommendation else "DRAFT"
    row = conn.execute(
        """INSERT INTO plataforma.capacity_assessments(id,tenant_id,installation_id,
        company_id,answers,recommended_profile,status,created_by) VALUES(%s,%s,%s,%s,%s::jsonb,%s,%s,%s)
        ON CONFLICT(id) DO NOTHING RETURNING id,installation_id,company_id,recommended_profile,status,version""",
        (assessment_id, tenant_id, installation_id, company_id, json.dumps(answers), recommendation, status, auth.user_id),
    ).fetchone()
    if not row:
        row = conn.execute(
            """SELECT id,installation_id,company_id,recommended_profile,status,version
            FROM plataforma.capacity_assessments WHERE tenant_id=%s AND id=%s""",
            (tenant_id, assessment_id),
        ).fetchone()
        if not row or row["installation_id"] != installation_id or row["company_id"] != company_id:
            raise HttpError(409, "Assessment identifier conflict", code="assessment_conflict")
        return {"assessment": row, "idempotent": True}
    _installation_state(conn, tenant_id, installation_id, "PLANNING")
    _audit(conn, auth, tenant_id, "capacity_assessment", row["id"], "assessment.created")
    return {"assessment": row, "idempotent": False}


def decide_assessment(conn, auth, tenant_id: UUID, assessment_id: UUID, payload: dict[str, Any]) -> dict[str, Any]:
    decision = _text(payload, "decision", 20)
    reason = _text(payload, "reason", 1000)
    version = payload.get("version")
    if decision not in {"APPROVED", "REJECTED"} or type(version) is not int or version < 1:
        raise HttpError(400, "Invalid assessment decision", code="invalid_request")
    row = conn.execute(
        """UPDATE plataforma.capacity_assessments SET status=%s,rationale=%s,decided_by=%s,
        decided_at=now(),version=version+1 WHERE tenant_id=%s AND id=%s AND version=%s
        AND status IN('DRAFT','REVIEW_REQUIRED') RETURNING id,installation_id,company_id,
        recommended_profile,status,rationale,version""",
        (decision, reason, auth.user_id, tenant_id, assessment_id, version),
    ).fetchone()
    if not row:
        raise HttpError(409, "Assessment version or state conflict", code="assessment_conflict")
    _audit(conn, auth, tenant_id, "capacity_assessment", assessment_id, f"assessment.{decision.lower()}")
    return {"assessment": row}


def create_plan(conn, auth, tenant_id: UUID, installation_id: UUID, payload: dict[str, Any]) -> dict[str, Any]:
    assessment_id = _uuid(payload.get("assessment_id"), "assessment_id")
    plan_version = payload.get("plan_version")
    manifest = payload.get("manifest")
    if type(plan_version) is not int or plan_version < 1:
        raise HttpError(400, "Invalid plan_version", code="invalid_request")
    try:
        validate_installation_manifest(manifest)
        digest = manifest_sha256(manifest)
    except ManifestValidationError as error:
        raise HttpError(400, str(error), code="invalid_manifest") from None
    installation = conn.execute(
        "SELECT installation_ref FROM plataforma.customer_installations WHERE tenant_id=%s AND id=%s",
        (tenant_id, installation_id),
    ).fetchone()
    if not installation or manifest["installation"]["ref"] != installation["installation_ref"]:
        raise HttpError(409, "Manifest installation mismatch", code="manifest_mismatch")
    if len(manifest["companies"]) != 1:
        raise HttpError(400, "The first control contract requires one company per plan", code="invalid_manifest")
    company_id = _uuid(manifest["companies"][0]["ref"], "manifest company ref")
    assessment = conn.execute(
        """SELECT company_id,recommended_profile,status FROM plataforma.capacity_assessments
        WHERE tenant_id=%s AND installation_id=%s AND id=%s""",
        (tenant_id, installation_id, assessment_id),
    ).fetchone()
    resource_ref = manifest["companies"][0]["resource_set_ref"]
    profile = next(item["profile"] for item in manifest["resource_sets"] if item["ref"] == resource_ref)
    if not assessment or assessment["status"] != "APPROVED" or assessment["company_id"] != company_id:
        raise HttpError(409, "Approved assessment mismatch", code="assessment_mismatch")
    if assessment["recommended_profile"] != profile:
        raise HttpError(409, "Assessment profile mismatch", code="assessment_profile_mismatch")
    row = conn.execute(
        """INSERT INTO plataforma.deployment_plans(tenant_id,installation_id,assessment_id,
        plan_version,manifest,manifest_sha256,status,created_by) VALUES(%s,%s,%s,%s,%s::jsonb,%s,
        'AWAITING_APPROVAL',%s) ON CONFLICT(installation_id,plan_version) DO NOTHING
        RETURNING id,assessment_id,plan_version,manifest_sha256,status,version""",
        (tenant_id, installation_id, assessment_id, plan_version, json.dumps(manifest), digest, auth.user_id),
    ).fetchone()
    if not row:
        row = conn.execute(
            """SELECT id,assessment_id,plan_version,manifest_sha256,status,version
            FROM plataforma.deployment_plans WHERE installation_id=%s AND plan_version=%s""",
            (installation_id, plan_version),
        ).fetchone()
        if row["manifest_sha256"].strip() != digest or row["assessment_id"] != assessment_id:
            raise HttpError(409, "Plan version conflict", code="plan_conflict")
        return {"plan": row, "idempotent": True}
    _installation_state(conn, tenant_id, installation_id, "AWAITING_APPROVAL", digest)
    _audit(conn, auth, tenant_id, "deployment_plan", row["id"], "deployment.plan.created", {"plan_sha256": digest})
    return {"plan": row, "idempotent": False}


def _materialize_bindings(conn, tenant_id: UUID, plan: dict[str, Any]) -> None:
    resources = {}
    for item in plan["manifest"]["resource_sets"]:
        row = conn.execute(
            """INSERT INTO plataforma.resource_sets(tenant_id,installation_id,resource_ref,
            profile,isolation,contract_version) VALUES(%s,%s,%s,%s,%s,%s)
            ON CONFLICT(installation_id,resource_ref) DO NOTHING RETURNING id,profile,isolation,contract_version""",
            (tenant_id, plan["installation_id"], item["ref"], item["profile"], item["isolation"], item["contract_version"]),
        ).fetchone()
        if not row:
            row = conn.execute(
                """SELECT id,profile,isolation,contract_version FROM plataforma.resource_sets
                WHERE tenant_id=%s AND installation_id=%s AND resource_ref=%s""",
                (tenant_id, plan["installation_id"], item["ref"]),
            ).fetchone()
            actual = (row["profile"], row["isolation"], row["contract_version"])
            expected = (item["profile"], item["isolation"], item["contract_version"])
            if actual != expected:
                raise HttpError(409, "Resource set reference conflict", code="resource_set_conflict")
        resources[item["ref"]] = row["id"]
    for company in plan["manifest"]["companies"]:
        company_id = _uuid(company["ref"], "manifest company ref")
        binding = conn.execute(
            """INSERT INTO plataforma.company_resource_bindings(tenant_id,company_id,
            installation_id,resource_set_id,status) VALUES(%s,%s,%s,%s,'PLANNED')
            ON CONFLICT(tenant_id,company_id) WHERE status IN('PLANNED','ACTIVE','MIGRATING') DO NOTHING
            RETURNING id,resource_set_id""",
            (tenant_id, company_id, plan["installation_id"], resources[company["resource_set_ref"]]),
        ).fetchone()
        if not binding:
            binding = conn.execute(
                """SELECT id,resource_set_id FROM plataforma.company_resource_bindings
                WHERE tenant_id=%s AND company_id=%s AND status IN('PLANNED','ACTIVE','MIGRATING')""",
                (tenant_id, company_id),
            ).fetchone()
            if not binding or binding["resource_set_id"] != resources[company["resource_set_ref"]]:
                raise HttpError(409, "Company binding conflict", code="binding_conflict")


def decide_plan(conn, auth, tenant_id: UUID, plan_id: UUID, payload: dict[str, Any]) -> dict[str, Any]:
    digest = _text(payload, "plan_sha256", 64)
    decision = _text(payload, "decision", 20)
    reason = _text(payload, "reason", 1000)
    if decision not in {"APPROVED", "REJECTED"}:
        raise HttpError(400, "Invalid plan decision", code="invalid_request")
    plan = conn.execute(
        """SELECT id,installation_id,manifest,manifest_sha256,status,version FROM plataforma.deployment_plans
        WHERE tenant_id=%s AND id=%s FOR UPDATE""",
        (tenant_id, plan_id),
    ).fetchone()
    if not plan:
        raise HttpError(404, "Plan not found", code="plan_not_found")
    if plan["manifest_sha256"].strip() != digest:
        raise HttpError(409, "Plan hash mismatch", code="plan_hash_mismatch")
    if plan["status"] == decision:
        _installation_state(conn, tenant_id, plan["installation_id"],
                            "PLANNING" if decision == "APPROVED" else "ACTION_REQUIRED", digest)
        return {"plan": plan, "idempotent": True}
    if plan["status"] != "AWAITING_APPROVAL":
        raise HttpError(409, "Plan state conflict", code="plan_conflict")
    conn.execute(
        """INSERT INTO plataforma.deployment_plan_approvals(tenant_id,plan_id,plan_sha256,
        decision,reason,actor_user_id) VALUES(%s,%s,%s,%s,%s,%s)""",
        (tenant_id, plan_id, digest, decision, reason, auth.user_id),
    )
    if decision == "APPROVED":
        _materialize_bindings(conn, tenant_id, plan)
    _installation_state(conn, tenant_id, plan["installation_id"],
                        "PLANNING" if decision == "APPROVED" else "ACTION_REQUIRED", digest)
    updated = conn.execute(
        """SELECT id,installation_id,manifest_sha256,status,version FROM plataforma.deployment_plans
        WHERE tenant_id=%s AND id=%s""",
        (tenant_id, plan_id),
    ).fetchone()
    return {"plan": updated, "idempotent": False}
