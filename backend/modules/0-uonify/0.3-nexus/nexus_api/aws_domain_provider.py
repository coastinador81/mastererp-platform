"""AWS domain adapter constrained to a persisted, immutable store-domain claim."""
import hashlib
from dataclasses import dataclass


class DomainClaimRejected(ValueError):
    pass


@dataclass(frozen=True)
class AwsDomainClaim:
    claim_id: str
    domain: str
    kind: str
    distribution_id: str
    cloudfront_domain: str
    hosted_zone_id: str | None = None


class AwsStoreDomainProvider:
    def __init__(self, claim, route53, acm, cloudfront, dns_resolver, https_probe):
        self.claim = claim
        self.route53 = route53
        self.acm = acm
        self.cloudfront = cloudfront
        self.dns_resolver = dns_resolver
        self.https_probe = https_probe

    def inspect_dns(self, domain):
        self._assert_domain(domain)
        if self.claim.kind == "MANAGED_SUBDOMAIN":
            if not self.claim.hosted_zone_id:
                raise DomainClaimRejected("claimed_hosted_zone_required")
            zone = self.route53.get_hosted_zone(Id=self.claim.hosted_zone_id)["HostedZone"]
            zone_name = zone["Name"].rstrip(".").lower()
            if domain.lower() != zone_name and not domain.lower().endswith("." + zone_name):
                raise DomainClaimRejected("hosted_zone_domain_mismatch")
            self.route53.change_resource_record_sets(
                HostedZoneId=self.claim.hosted_zone_id,
                ChangeBatch={"Comment": f"MasterERP domain claim {self.claim.claim_id}",
                             "Changes": [{"Action": "UPSERT",
                                          "ResourceRecordSet": {
                                              "Name": domain, "Type": "CNAME", "TTL": 300,
                                              "ResourceRecords": [{"Value": self.claim.cloudfront_domain}]}}]})
        values = {value.rstrip(".").lower() for value in self.dns_resolver(domain)}
        verified = self.claim.cloudfront_domain.rstrip(".").lower() in values
        return {"verified": verified,
                "instructions": {} if verified else {
                    "name": domain, "type": "CNAME",
                    "value": self.claim.cloudfront_domain}}

    def ensure_certificate(self, domain, references):
        self._assert_domain(domain)
        certificate_arn = references.get("certificate_arn")
        if not certificate_arn:
            value = self.acm.request_certificate(
                DomainName=domain, ValidationMethod="DNS",
                IdempotencyToken=hashlib.sha256(self.claim.claim_id.encode()).hexdigest()[:32],
                Tags=[{"Key": "MasterERPDomainClaim", "Value": self.claim.claim_id}])
            certificate_arn = value["CertificateArn"]
        certificate = self.acm.describe_certificate(CertificateArn=certificate_arn)["Certificate"]
        if certificate.get("DomainName", "").lower() != domain.lower():
            raise DomainClaimRejected("certificate_domain_mismatch")
        return {"certificate_arn": certificate_arn,
                "status": certificate.get("Status", "PENDING_VALIDATION")}

    def ensure_publication(self, domain, references):
        self._assert_domain(domain)
        certificate_arn = references.get("certificate_arn")
        if not certificate_arn:
            raise DomainClaimRejected("claimed_certificate_required")
        value = self.cloudfront.get_distribution_config(Id=self.claim.distribution_id)
        config = value["DistributionConfig"]
        aliases = list(config.get("Aliases", {}).get("Items") or [])
        if any(alias.lower() != domain.lower() for alias in aliases):
            raise DomainClaimRejected("distribution_not_dedicated_to_claim")
        if domain not in aliases:
            aliases.append(domain)
        config["Aliases"] = {"Quantity": len(aliases), "Items": aliases}
        config["ViewerCertificate"] = {
            "ACMCertificateArn": certificate_arn,
            "SSLSupportMethod": "sni-only",
            "MinimumProtocolVersion": "TLSv1.2_2021",
            "CertificateSource": "acm",
        }
        updated = self.cloudfront.update_distribution(
            Id=self.claim.distribution_id, IfMatch=value["ETag"], DistributionConfig=config)
        distribution = updated["Distribution"]
        return {"distribution_id": self.claim.distribution_id,
                "status": distribution.get("Status", "InProgress").upper()}

    def probe_https(self, domain):
        self._assert_domain(domain)
        return bool(self.https_probe(domain))

    def _assert_domain(self, domain):
        if domain.strip().rstrip(".").lower() != self.claim.domain.strip().rstrip(".").lower():
            raise DomainClaimRejected("domain_outside_claim")
