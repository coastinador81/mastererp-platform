"""Política versionada y determinista para perfil y aislamiento de instalaciones."""
from dataclasses import dataclass


POLICY_VERSION = "installation-profile-v1"
STANDARD_LIMITS = {
    "monthly_orders": 30_000,
    "sku_count": 100_000,
    "concurrent_users": 100,
}


@dataclass(frozen=True)
class InstallationEvaluation:
    policy_version: str
    profile: str
    isolation: str
    review_required: bool
    reasons: tuple[str, ...]
    blockers: tuple[str, ...]

    def public(self):
        return {
            "policyVersion": self.policy_version,
            "profile": self.profile,
            "isolation": self.isolation,
            "reviewRequired": self.review_required,
            "reasons": list(self.reasons),
            "blockers": list(self.blockers),
        }


def evaluate_installation(modules, assessment):
    """Evalúa hechos operativos; el navegador nunca selecciona el resource set."""
    relational_reasons = []
    review_blockers = []

    if "erp.finance" in modules:
        relational_reasons.append(
            "Finanzas completa requiere actualmente el perfil relacional.")
    if assessment.monthlyOrders >= STANDARD_LIMITS["monthly_orders"]:
        relational_reasons.append(
            "El volumen previsto alcanza 30.000 pedidos mensuales o más.")
    if assessment.skuCount >= STANDARD_LIMITS["sku_count"]:
        relational_reasons.append(
            "El catálogo previsto alcanza 100.000 SKU o más.")
    if assessment.concurrentUsers >= STANDARD_LIMITS["concurrent_users"]:
        relational_reasons.append(
            "La concurrencia prevista alcanza 100 usuarios o más.")

    isolation = "DEDICATED" if assessment.requiresDedicatedIsolation else "POOLED"
    if assessment.requiresDedicatedIsolation:
        review_blockers.append(
            "La exclusividad contractual o regulatoria debe aprobarse antes de aprovisionar.")
    if assessment.annualGrowthPercent >= 100:
        review_blockers.append(
            "El crecimiento anual previsto requiere validar la capacidad pico y el presupuesto.")

    profile = "SCALE_RELATIONAL" if relational_reasons else "STANDARD_SERVERLESS"
    reasons = relational_reasons or [
        "Los módulos y la carga declarada caben en el perfil serverless inicial."
    ]
    reasons.append(
        "El resource set será exclusivo." if isolation == "DEDICATED"
        else "El resource set podrá compartirse solo entre empresas de esta instalación."
    )
    return InstallationEvaluation(
        policy_version=POLICY_VERSION,
        profile=profile,
        isolation=isolation,
        review_required=bool(review_blockers),
        reasons=tuple(reasons),
        blockers=tuple(review_blockers),
    )
