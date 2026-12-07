"""Provider-neutral, idempotent storefront-domain state machine."""
from dataclasses import dataclass, field
from typing import Any, Protocol


class DomainProvider(Protocol):
    def inspect_dns(self, domain: str) -> dict[str, Any]: ...
    def ensure_certificate(self, domain: str, references: dict[str, Any]) -> dict[str, Any]: ...
    def ensure_publication(self, domain: str, references: dict[str, Any]) -> dict[str, Any]: ...
    def probe_https(self, domain: str) -> bool: ...


@dataclass(frozen=True)
class DomainRecord:
    domain: str
    kind: str
    status: str
    references: dict[str, Any] = field(default_factory=dict)
    dns_instructions: dict[str, Any] = field(default_factory=dict)
    last_error: str | None = None


@dataclass(frozen=True)
class ReconcileResult:
    status: str
    references: dict[str, Any]
    dns_instructions: dict[str, Any]
    last_error: str | None = None
    verified: bool = False


class DomainReconciler:
    def __init__(self, provider: DomainProvider):
        self.provider = provider

    def reconcile(self, record: DomainRecord) -> ReconcileResult:
        if record.status in {"ACTIVE", "REMOVED"}:
            return self._same(record, record.status == "ACTIVE")
        if record.status in {"DRAFT", "REMOVING"}:
            return self._same(record)
        try:
            if record.status in {"DNS_PENDING", "FAILED"}:
                dns = self.provider.inspect_dns(record.domain)
                if not dns.get("verified"):
                    return ReconcileResult("DNS_PENDING", record.references,
                                           dns.get("instructions") or record.dns_instructions)
                certificate = self.provider.ensure_certificate(record.domain, record.references)
                return ReconcileResult("CERTIFICATE_PENDING",
                                       self._merge(record.references, certificate), {})
            if record.status == "CERTIFICATE_PENDING":
                certificate = self.provider.ensure_certificate(record.domain, record.references)
                references = self._merge(record.references, certificate)
                if certificate.get("status") != "ISSUED":
                    return ReconcileResult("CERTIFICATE_PENDING", references,
                                           record.dns_instructions)
                publication = self.provider.ensure_publication(record.domain, references)
                return ReconcileResult("PUBLISHING", self._merge(references, publication), {})
            if record.status == "PUBLISHING":
                publication = self.provider.ensure_publication(record.domain, record.references)
                references = self._merge(record.references, publication)
                if publication.get("status") != "DEPLOYED":
                    return ReconcileResult("PUBLISHING", references, {})
                return ReconcileResult("READY", references, {})
            if record.status == "READY":
                if not self.provider.probe_https(record.domain):
                    return self._same(record)
                return ReconcileResult("ACTIVE", record.references, {}, None, True)
            raise ValueError("unsupported_domain_status")
        except Exception as error:
            return ReconcileResult("FAILED", record.references, record.dns_instructions,
                                   self._safe_error(error))

    @staticmethod
    def _merge(current, update):
        return {**current, **{key: value for key, value in update.items()
                             if key != "status" and value is not None}}

    @staticmethod
    def _safe_error(error):
        return (str(error).strip() or error.__class__.__name__)[:500]

    @staticmethod
    def _same(record, verified=False):
        return ReconcileResult(record.status, record.references, record.dns_instructions,
                               record.last_error, verified)
