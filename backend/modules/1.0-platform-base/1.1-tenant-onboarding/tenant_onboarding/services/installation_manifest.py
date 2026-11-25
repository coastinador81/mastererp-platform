import hashlib
import json
import re
from typing import Any


SCHEMA_VERSION = "mastererp-installation-v1"
SUPPORTED_PROFILES = frozenset({"STANDARD_SERVERLESS", "SCALE_RELATIONAL"})
SUPPORTED_ISOLATIONS = frozenset({"POOLED", "DEDICATED"})
SUPPORTED_ENVIRONMENTS = frozenset({"DEV", "STAGING", "PRODUCTION"})
_REF = re.compile(r"^[a-z0-9][a-z0-9._-]{2,99}$")
_ENTITLEMENT = re.compile(r"^[a-z0-9]+(?:[._-][a-z0-9]+)*@[1-9][0-9]*$")
_SENSITIVE_KEYS = frozenset(
    {
        "access_key",
        "access_key_id",
        "authorization",
        "client_secret",
        "credential",
        "jwt",
        "password",
        "private_key",
        "refresh_token",
        "secret",
        "secret_access_key",
        "token",
    }
)


class ManifestValidationError(ValueError):
    """The installation plan is not safe or deterministic enough to approve."""


def _object(value: Any, path: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ManifestValidationError(f"{path} must be an object")
    return value


def _list(value: Any, path: str) -> list[Any]:
    if not isinstance(value, list) or not value:
        raise ManifestValidationError(f"{path} must be a non-empty array")
    return value


def _ref(value: Any, path: str) -> str:
    if not isinstance(value, str) or not _REF.fullmatch(value):
        raise ManifestValidationError(f"{path} must be an opaque reference")
    return value


def _reject_sensitive_material(value: Any, path: str = "manifest") -> None:
    if isinstance(value, dict):
        for key, item in value.items():
            normalized = str(key).lower().replace("-", "_")
            if normalized in _SENSITIVE_KEYS:
                raise ManifestValidationError(f"{path}.{key} contains forbidden sensitive material")
            _reject_sensitive_material(item, f"{path}.{key}")
    elif isinstance(value, list):
        for index, item in enumerate(value):
            _reject_sensitive_material(item, f"{path}[{index}]")


def validate_installation_manifest(manifest: Any) -> dict[str, Any]:
    root = _object(manifest, "manifest")
    _reject_sensitive_material(root)
    allowed_root = {"schema_version", "installation", "companies", "resource_sets"}
    if set(root) != allowed_root:
        raise ManifestValidationError("manifest fields do not match mastererp-installation-v1")
    if root["schema_version"] != SCHEMA_VERSION:
        raise ManifestValidationError(f"schema_version must be {SCHEMA_VERSION}")

    installation = _object(root["installation"], "installation")
    required_installation = {"ref", "environment", "region", "foundation_version", "source_release"}
    if set(installation) != required_installation:
        raise ManifestValidationError("installation fields do not match mastererp-installation-v1")
    _ref(installation["ref"], "installation.ref")
    if installation["environment"] not in SUPPORTED_ENVIRONMENTS:
        raise ManifestValidationError("installation.environment is unsupported")
    for field in ("region", "foundation_version", "source_release"):
        if not isinstance(installation[field], str) or not installation[field].strip():
            raise ManifestValidationError(f"installation.{field} must be a non-empty string")

    resource_sets = _list(root["resource_sets"], "resource_sets")
    resource_set_refs: set[str] = set()
    for index, raw in enumerate(resource_sets):
        item = _object(raw, f"resource_sets[{index}]")
        if set(item) != {"ref", "profile", "isolation", "contract_version"}:
            raise ManifestValidationError(f"resource_sets[{index}] fields are invalid")
        ref = _ref(item["ref"], f"resource_sets[{index}].ref")
        if ref in resource_set_refs:
            raise ManifestValidationError(f"duplicate resource set reference: {ref}")
        resource_set_refs.add(ref)
        if item["profile"] not in SUPPORTED_PROFILES:
            raise ManifestValidationError(f"resource_sets[{index}].profile is unsupported")
        if item["isolation"] not in SUPPORTED_ISOLATIONS:
            raise ManifestValidationError(f"resource_sets[{index}].isolation is unsupported")
        if type(item["contract_version"]) is not int or item["contract_version"] < 1:
            raise ManifestValidationError(f"resource_sets[{index}].contract_version must be positive")

    companies = _list(root["companies"], "companies")
    company_refs: set[str] = set()
    for index, raw in enumerate(companies):
        item = _object(raw, f"companies[{index}]")
        if set(item) != {"ref", "resource_set_ref", "entitlements"}:
            raise ManifestValidationError(f"companies[{index}] fields are invalid")
        ref = _ref(item["ref"], f"companies[{index}].ref")
        if ref in company_refs:
            raise ManifestValidationError(f"duplicate company reference: {ref}")
        company_refs.add(ref)
        resource_set_ref = _ref(item["resource_set_ref"], f"companies[{index}].resource_set_ref")
        if resource_set_ref not in resource_set_refs:
            raise ManifestValidationError(f"company {ref} references an unknown resource set")
        entitlements = _list(item["entitlements"], f"companies[{index}].entitlements")
        if len(entitlements) != len(set(entitlements)):
            raise ManifestValidationError(f"company {ref} contains duplicate entitlements")
        if any(not isinstance(code, str) or not _ENTITLEMENT.fullmatch(code) for code in entitlements):
            raise ManifestValidationError(f"company {ref} contains an invalid entitlement")

    return root


def canonical_manifest(manifest: Any) -> str:
    validated = validate_installation_manifest(manifest)
    return json.dumps(validated, ensure_ascii=False, separators=(",", ":"), sort_keys=True)


def manifest_sha256(manifest: Any) -> str:
    return hashlib.sha256(canonical_manifest(manifest).encode("utf-8")).hexdigest()
