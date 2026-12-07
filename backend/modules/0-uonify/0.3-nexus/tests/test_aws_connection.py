import unittest
from datetime import datetime, timezone

from nexus_api.aws_connection import AwsConnectionRejected, AwsConnectionVerifier


class SourceSts:
    def __init__(self):
        self.request = None

    def assume_role(self, **request):
        self.request = request
        return {"Credentials": {"AccessKeyId": "temporary", "SecretAccessKey": "temporary-secret",
                                "SessionToken": "temporary-session"}}


class AssumedSts:
    def __init__(self, account="123456789012"):
        self.account = account

    def get_caller_identity(self):
        return {"Account": self.account,
                "Arn": f"arn:aws:sts::{self.account}:assumed-role/MasterERP-ConnectionVerifier/test"}


class AwsConnectionVerifierTest(unittest.TestCase):
    def setUp(self):
        self.source = SourceSts()
        self.factory_credentials = None

        def factory(credentials, region):
            self.factory_credentials = credentials
            self.factory_region = region
            return AssumedSts()

        self.verifier = AwsConnectionVerifier(
            self.source, factory,
            now=lambda: datetime(2026, 12, 3, tzinfo=timezone.utc))
        self.request = dict(
            installation_id="11111111-1111-4111-8111-111111111111",
            account_id="123456789012", region="eu-west-1",
            role_arn="arn:aws:iam::123456789012:role/MasterERP-ConnectionVerifier-test",
            external_id="installation-specific-external-id-12345",
        )

    def test_uses_external_id_and_fifteen_minute_session(self):
        evidence = self.verifier.verify(**self.request)
        self.assertEqual(self.source.request["ExternalId"], self.request["external_id"])
        self.assertEqual(self.source.request["DurationSeconds"], 900)
        self.assertEqual(evidence.account_id, "123456789012")
        self.assertFalse(hasattr(evidence, "credentials"))

    def test_account_in_role_arn_must_match(self):
        self.request["role_arn"] = self.request["role_arn"].replace("123456789012", "999999999999")
        with self.assertRaisesRegex(AwsConnectionRejected, "invalid_aws_connection"):
            self.verifier.verify(**self.request)
        self.assertIsNone(self.source.request)

    def test_external_id_is_bounded(self):
        self.request["external_id"] = "short"
        with self.assertRaisesRegex(AwsConnectionRejected, "invalid_external_id"):
            self.verifier.verify(**self.request)

    def test_assumed_identity_must_match_expected_account(self):
        self.verifier.assumed_sts_factory = lambda credentials, region: AssumedSts("999999999999")
        with self.assertRaisesRegex(AwsConnectionRejected, "aws_account_mismatch"):
            self.verifier.verify(**self.request)


if __name__ == "__main__":
    unittest.main()
