import json
from copy import deepcopy
from pathlib import Path

import pytest

from tenant_onboarding.services.installation_manifest import (
    ManifestValidationError,
    canonical_manifest,
    manifest_sha256,
    validate_installation_manifest,
)


FIXTURES = Path(__file__).with_name("fixtures")


def load_fixture(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


@pytest.mark.parametrize(
    ("name", "profile"),
    [
        ("portugal-standard-installation.json", "STANDARD_SERVERLESS"),
        ("tumandaito-relational-installation.json", "SCALE_RELATIONAL"),
    ],
)
def test_reference_installations_are_valid(name, profile):
    manifest = load_fixture(name)
    assert validate_installation_manifest(manifest) is manifest
    assert manifest["resource_sets"][0]["profile"] == profile
    assert len(manifest_sha256(manifest)) == 64


def test_hash_is_independent_from_json_key_order():
    manifest = load_fixture("portugal-standard-installation.json")
    reordered = {key: manifest[key] for key in reversed(manifest)}
    assert canonical_manifest(reordered) == canonical_manifest(manifest)
    assert manifest_sha256(reordered) == manifest_sha256(manifest)


def test_company_cannot_reference_an_unknown_resource_set():
    manifest = load_fixture("portugal-standard-installation.json")
    manifest["companies"][0]["resource_set_ref"] = "missing-resource-set"
    with pytest.raises(ManifestValidationError, match="unknown resource set"):
        validate_installation_manifest(manifest)


def test_duplicate_company_binding_is_rejected():
    manifest = load_fixture("portugal-standard-installation.json")
    manifest["companies"].append(deepcopy(manifest["companies"][0]))
    with pytest.raises(ManifestValidationError, match="duplicate company"):
        validate_installation_manifest(manifest)


@pytest.mark.parametrize("field", ["secret", "access_key_id", "refresh-token"])
def test_sensitive_material_is_rejected_at_any_depth(field):
    manifest = load_fixture("portugal-standard-installation.json")
    manifest["companies"][0][field] = "must-not-be-here"
    with pytest.raises(ManifestValidationError, match="sensitive material"):
        validate_installation_manifest(manifest)
