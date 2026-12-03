import unittest

from nexus_api.domain_reconciler import DomainRecord, DomainReconciler


class Provider:
    def __init__(self):
        self.dns_verified = False
        self.certificate_status = "PENDING_VALIDATION"
        self.publication_status = "IN_PROGRESS"
        self.https = False

    def inspect_dns(self, domain):
        return {"verified": self.dns_verified,
                "instructions": {"type": "CNAME", "name": domain,
                                 "value": "target.example"}}

    def ensure_certificate(self, domain, references):
        return {"certificate_arn": references.get(
                    "certificate_arn", "arn:aws:acm:us-east-1:1:certificate/test"),
                "status": self.certificate_status}

    def ensure_publication(self, domain, references):
        return {"distribution_id": references.get("distribution_id", "DIST1"),
                "status": self.publication_status}

    def probe_https(self, domain):
        return self.https


class DomainReconcilerTest(unittest.TestCase):
    def setUp(self):
        self.provider = Provider()
        self.reconciler = DomainReconciler(self.provider)

    def test_waits_for_dns_with_actionable_instructions(self):
        result = self.reconciler.reconcile(
            DomainRecord("shop.example", "CUSTOM", "DNS_PENDING"))
        self.assertEqual(result.status, "DNS_PENDING")
        self.assertEqual(result.dns_instructions["type"], "CNAME")

    def test_advances_one_durable_step_per_run(self):
        self.provider.dns_verified = True
        first = self.reconciler.reconcile(
            DomainRecord("shop.example", "CUSTOM", "DNS_PENDING"))
        self.assertEqual(first.status, "CERTIFICATE_PENDING")
        self.provider.certificate_status = "ISSUED"
        second = self.reconciler.reconcile(
            DomainRecord("shop.example", "CUSTOM", first.status, first.references))
        self.assertEqual(second.status, "PUBLISHING")
        self.provider.publication_status = "DEPLOYED"
        third = self.reconciler.reconcile(
            DomainRecord("shop.example", "CUSTOM", second.status, second.references))
        self.assertEqual(third.status, "READY")
        self.provider.https = True
        fourth = self.reconciler.reconcile(
            DomainRecord("shop.example", "CUSTOM", third.status, third.references))
        self.assertEqual(fourth.status, "ACTIVE")
        self.assertTrue(fourth.verified)

    def test_active_is_idempotent(self):
        result = self.reconciler.reconcile(
            DomainRecord("shop.example", "CUSTOM", "ACTIVE", {"distribution_id": "D"}))
        self.assertEqual(result.status, "ACTIVE")
        self.assertTrue(result.verified)

    def test_provider_error_is_sanitized_and_bounded(self):
        self.provider.inspect_dns = lambda domain: (_ for _ in ()).throw(
            RuntimeError("x" * 700))
        result = self.reconciler.reconcile(
            DomainRecord("shop.example", "CUSTOM", "DNS_PENDING"))
        self.assertEqual(result.status, "FAILED")
        self.assertEqual(len(result.last_error), 500)


if __name__ == "__main__":
    unittest.main()
