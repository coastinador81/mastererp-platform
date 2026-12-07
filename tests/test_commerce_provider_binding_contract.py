import copy
import json
import unittest
from pathlib import Path

from jsonschema import Draft7Validator


ROOT = Path(__file__).resolve().parents[1]
SCHEMA = json.loads(
    (ROOT / "frontend/shared/api-contracts/commerce-provider-binding-v1.schema.json").read_text()
)


def shipping_binding():
    return {
        "schema_version": "commerce-provider-binding-v1",
        "company_ref": "company.portugal",
        "capability": "SHIPPING",
        "provider_code": "ctt-expresso",
        "nexus_connection": {
            "ref": "connection.ctt.portugal",
            "status": "CONNECTED",
            "verified_at": "2026-11-26T12:00:00Z",
            "version": 1,
        },
        "operational_binding": {
            "ref": "binding.ctt.portugal",
            "connection_ref": "connection.ctt.portugal",
            "owner_domain": "TRANSPORT",
            "status": "OPERATIONAL",
            "version": 1,
        },
        "publications": [{"store_ref": "store.portugal", "status": "PUBLISHED", "version": 1}],
    }


class CommerceProviderBindingContractTests(unittest.TestCase):
    def setUp(self):
        self.validator = Draft7Validator(SCHEMA)

    def assert_valid(self, value):
        self.assertEqual([], list(self.validator.iter_errors(value)))

    def assert_invalid(self, value):
        self.assertTrue(list(self.validator.iter_errors(value)))

    def test_connected_operational_shipping_provider_can_be_published(self):
        self.assert_valid(shipping_binding())

    def test_disconnected_provider_cannot_remain_operational_or_published(self):
        value = shipping_binding()
        value["nexus_connection"]["status"] = "REAUTHORIZE"
        self.assert_invalid(value)

    def test_draft_provider_cannot_be_published(self):
        value = shipping_binding()
        value["operational_binding"]["status"] = "DRAFT"
        self.assert_invalid(value)

    def test_payment_provider_belongs_to_finance(self):
        value = shipping_binding()
        value["capability"] = "PAYMENTS"
        value["provider_code"] = "stripe"
        self.assert_invalid(value)
        value["operational_binding"]["owner_domain"] = "FINANCE"
        self.assert_valid(value)

    def test_contract_rejects_credentials_and_unknown_fields(self):
        value = copy.deepcopy(shipping_binding())
        value["nexus_connection"]["api_key"] = "must-not-cross-the-contract"
        self.assert_invalid(value)


if __name__ == "__main__":
    unittest.main()
