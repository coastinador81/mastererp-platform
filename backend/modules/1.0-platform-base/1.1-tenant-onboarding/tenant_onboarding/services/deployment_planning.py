import hashlib
import json
from typing import Any

from tenant_security.http import HttpError

from tenant_onboarding.services.installation_manifest import validate_installation_manifest


INTENT_SCHEMA = "deployment-intent-v1"
MODE_STAGES = {
    "ADOPT_EXISTING": ("DISCOVER", "COMPARE", "REVIEW_CHANGE_SET"),
    "CREATE_NEW": ("BOOTSTRAP", "FOUNDATION", "RESOURCE_SETS", "MODULES", "REVIEW_CHANGE_SET"),
}


def _component(kind: str, ref: str, **attributes: Any) -> dict[str, Any]:
    return {"kind": kind, "ref": ref, **attributes}


def build_deployment_intent(
    manifest: dict[str, Any],
    plan_sha256: str,
    operation_mode: str,
    target: dict[str, str],
) -> dict[str, Any]:
    validated = validate_installation_manifest(manifest)
    if operation_mode not in MODE_STAGES:
        raise HttpError(400, "Invalid deployment mode", code="invalid_deployment_mode")
    if target["region"] != validated["installation"]["region"]:
        raise HttpError(409, "Target region differs from approved plan", code="deployment_target_mismatch")

    components = [
        _component(
            "FOUNDATION",
            "installation-foundation",
            version=validated["installation"]["foundation_version"],
        )
    ]
    components.extend(
        _component(
            "RESOURCE_SET",
            item["ref"],
            profile=item["profile"],
            isolation=item["isolation"],
            contract_version=item["contract_version"],
        )
        for item in sorted(validated["resource_sets"], key=lambda value: value["ref"])
    )
    entitlements = sorted(
        {code for company in validated["companies"] for code in company["entitlements"]}
    )
    components.extend(_component("ENTITLEMENT", code) for code in entitlements)

    intent = {
        "schema_version": INTENT_SCHEMA,
        "plan_sha256": plan_sha256,
        "operation_mode": operation_mode,
        "installation_ref": validated["installation"]["ref"],
        "source_release": validated["installation"]["source_release"],
        "target": target,
        "stages": list(MODE_STAGES[operation_mode]),
        "components": components,
    }
    canonical = json.dumps(intent, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    return {**intent, "intent_sha256": hashlib.sha256(canonical.encode("utf-8")).hexdigest()}
