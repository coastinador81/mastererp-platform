import json
from pathlib import Path

import pytest

from tenant_security.http import HttpError
from tenant_onboarding.services.deployment_planning import build_deployment_intent


FIXTURES = Path(__file__).parent / "fixtures"
HASH = "a" * 64


def fixture(name):
    return json.loads((FIXTURES / name).read_text())


def target(region, stack="mastererp-customer-installation"):
    return {
        "account_id": "277352717693",
        "region": region,
        "connection_ref": "nexus:aws:customer",
        "stack_name": stack,
    }


@pytest.mark.parametrize(
    ("name", "mode", "region", "stages"),
    [
        ("tumandaito-relational-installation.json", "ADOPT_EXISTING", "us-west-1",
         ["DISCOVER", "COMPARE", "REVIEW_CHANGE_SET"]),
        ("portugal-standard-installation.json", "CREATE_NEW", "eu-west-1",
         ["BOOTSTRAP", "FOUNDATION", "RESOURCE_SETS", "MODULES", "REVIEW_CHANGE_SET"]),
    ],
)
def test_intent_is_deterministic_for_both_profiles(name, mode, region, stages):
    manifest = fixture(name)
    first = build_deployment_intent(manifest, HASH, mode, target(region))
    second = build_deployment_intent(manifest, HASH, mode, target(region))
    assert first == second
    assert first["stages"] == stages
    assert len(first["intent_sha256"]) == 64
    assert first["components"][0]["ref"] == "installation-foundation"


def test_intent_rejects_region_outside_approved_manifest():
    with pytest.raises(HttpError) as failure:
        build_deployment_intent(
            fixture("portugal-standard-installation.json"), HASH, "CREATE_NEW", target("us-west-1")
        )
    assert failure.value.code == "deployment_target_mismatch"


def test_intent_contains_unique_sorted_entitlements():
    result = build_deployment_intent(
        fixture("tumandaito-relational-installation.json"), HASH, "ADOPT_EXISTING", target("us-west-1")
    )
    entitlements = [item["ref"] for item in result["components"] if item["kind"] == "ENTITLEMENT"]
    assert entitlements == sorted(set(entitlements))
