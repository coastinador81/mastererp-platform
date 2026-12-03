import unittest

from nexus_api.aws_domain_provider import (
    AwsDomainClaim, AwsStoreDomainProvider, DomainClaimRejected,
)


class Client:
    def __init__(self): self.calls = []
    def change_resource_record_sets(self, **value): self.calls.append(("dns", value))
    def get_hosted_zone(self, **value):
        self.calls.append(("zone", value)); return {"HostedZone": {"Name": "example.com."}}
    def request_certificate(self, **value):
        self.calls.append(("request", value)); return {"CertificateArn": "arn:cert:claim"}
    def describe_certificate(self, **value):
        self.calls.append(("describe", value))
        domain = "other.example.com" if value["CertificateArn"] == "arn:other" else "qa.example.com"
        return {"Certificate": {"DomainName": domain, "Status": "ISSUED"}}
    def get_distribution_config(self, **value):
        self.calls.append(("get", value))
        return {"ETag": "one", "DistributionConfig": {"Aliases": {"Quantity": 0}}}
    def update_distribution(self, **value):
        self.calls.append(("update", value)); return {"Distribution": {"Status": "Deployed"}}


class AwsStoreDomainProviderTest(unittest.TestCase):
    def setUp(self):
        self.aws = Client()
        self.claim = AwsDomainClaim("claim-1", "qa.example.com", "MANAGED_SUBDOMAIN",
                                    "DIST1", "d123.cloudfront.net", "ZONE1")
        self.provider = AwsStoreDomainProvider(
            self.claim, self.aws, self.aws, self.aws,
            lambda domain: ["d123.cloudfront.net"], lambda domain: True)

    def test_manages_only_claimed_domain_and_resources(self):
        self.assertTrue(self.provider.inspect_dns("qa.example.com")["verified"])
        certificate = self.provider.ensure_certificate("qa.example.com", {})
        publication = self.provider.ensure_publication("qa.example.com", certificate)
        self.assertEqual(publication["distribution_id"], "DIST1")
        update = [value for name, value in self.aws.calls if name == "update"][0]
        self.assertEqual(update["Id"], "DIST1")
        self.assertEqual(update["DistributionConfig"]["Aliases"]["Items"], ["qa.example.com"])

    def test_rejects_every_operation_for_an_unclaimed_domain(self):
        for operation in (
            lambda: self.provider.inspect_dns("other.example.com"),
            lambda: self.provider.ensure_certificate("other.example.com", {}),
            lambda: self.provider.ensure_publication("other.example.com", {"certificate_arn": "x"}),
            lambda: self.provider.probe_https("other.example.com"),
        ):
            with self.assertRaisesRegex(DomainClaimRejected, "domain_outside_claim"):
                operation()
        self.assertEqual(self.aws.calls, [])

    def test_rejects_certificate_for_another_domain(self):
        with self.assertRaisesRegex(DomainClaimRejected, "certificate_domain_mismatch"):
            self.provider.ensure_certificate("qa.example.com", {"certificate_arn": "arn:other"})

    def test_rejects_shared_distribution_to_avoid_touching_other_aliases(self):
        def shared(**value):
            return {"ETag": "one", "DistributionConfig": {
                "Aliases": {"Quantity": 1, "Items": ["other.example.com"]}}}
        self.aws.get_distribution_config = shared
        with self.assertRaisesRegex(DomainClaimRejected, "distribution_not_dedicated_to_claim"):
            self.provider.ensure_publication(
                "qa.example.com", {"certificate_arn": "arn:cert:claim"})


if __name__ == "__main__": unittest.main()
