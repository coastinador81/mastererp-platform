import copy
import json
import unittest
from pathlib import Path

from jsonschema import Draft7Validator, FormatChecker


ROOT = Path(__file__).resolve().parents[1]
SCHEMA = json.loads(
    (ROOT / "frontend/shared/api-contracts/payment-provider-onboarding-v1.schema.json").read_text()
)


class PaymentProviderOnboardingContractTests(unittest.TestCase):
    def setUp(self):
        # El runner Debian de CI todavía incluye jsonschema 3.x. Draft 7 valida
        # las palabras usadas por este contrato y también resuelve sus punteros
        # locales en $defs, sin rebajar el $schema publicado (2020-12).
        self.validator = Draft7Validator(SCHEMA, format_checker=FormatChecker())

    def assert_valid(self, value):
        self.assertEqual([], list(self.validator.iter_errors(value)))

    def assert_invalid(self, value):
        self.assertTrue(list(self.validator.iter_errors(value)))

    def test_accepts_both_supported_setup_modes(self):
        for mode in ("CONNECT_EXISTING", "CREATE_NEW"):
            self.assert_valid({
                "schema_version": "payment-provider-onboarding-v1",
                "company_ref": "company.portugal",
                "provider_code": "stripe",
                "setup_mode": mode,
            })

    def test_action_required_returns_only_short_lived_https_redirect(self):
        self.assert_valid({
            "schema_version": "payment-provider-onboarding-v1",
            "connection_ref": "connection.stripe.portugal",
            "provider_code": "stripe",
            "setup_mode": "CREATE_NEW",
            "status": "ACTION_REQUIRED",
            "action": {
                "type": "REDIRECT",
                "url": "https://connect.stripe.example.test/onboard",
                "expires_at": "2026-11-26T22:00:00Z",
            },
            "version": 1,
        })

    def test_rejects_credentials_and_unexpected_return_urls(self):
        request = {
            "schema_version": "payment-provider-onboarding-v1",
            "company_ref": "company.portugal",
            "provider_code": "stripe",
            "setup_mode": "CREATE_NEW",
        }
        for key, value in (("api_key", "not-allowed"), ("return_url", "https://attacker.example")):
            invalid = copy.deepcopy(request)
            invalid[key] = value
            self.assert_invalid(invalid)

    def test_connected_result_cannot_keep_redirect_action(self):
        result = {
            "schema_version": "payment-provider-onboarding-v1",
            "connection_ref": "connection.stripe.portugal",
            "provider_code": "stripe",
            "setup_mode": "CONNECT_EXISTING",
            "status": "CONNECTED",
            "action": None,
            "version": 2,
        }
        self.assert_valid(result)
        result["action"] = {
            "type": "REDIRECT",
            "url": "https://connect.stripe.example.test/expired",
            "expires_at": "2026-11-26T22:00:00Z",
        }
        self.assert_invalid(result)


if __name__ == "__main__":
    unittest.main()
