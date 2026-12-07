"""Assign a Cognito owner verified by the trusted control-plane signer."""
import os
from uuid import UUID

from tenant_security.http import HttpError


def _confirmed_identity(email: str, payload: dict) -> tuple[str, str]:
    issuer = os.environ.get("COGNITO_ISSUER")
    identity = payload.get("confirmed_identity")
    if not issuer or not isinstance(identity, dict):
        raise HttpError(503, "Identity configuration unavailable", code="identity_not_configured")
    if (identity.get("issuer") != issuer or str(identity.get("email") or "").lower() != email
            or not isinstance(identity.get("subject"), str) or not identity["subject"]):
        raise HttpError(403, "Verified owner identity mismatch", code="owner_identity_mismatch")
    return issuer, identity["subject"]


def assign_owner(conn, tenant_id: str, payload: dict) -> dict:
    email = str(payload.get("email") or "").strip().lower()
    if not email or "@" not in email or len(email) > 254:
        raise HttpError(400, "A valid owner email is required", code="invalid_owner_email")
    issuer, subject = _confirmed_identity(email, payload)
    conn.execute("SELECT set_config('app.current_operation','customer.owner.assign',true)")
    row = conn.execute(
        "SELECT plataforma.register_confirmed_tenant_owner(%s,%s,%s,%s) AS user_id",
        (UUID(tenant_id), email, issuer, subject),
    ).fetchone()
    if not row or not row["user_id"]:
        raise HttpError(
            409,
            "The owner must sign in to MasterERP before access can be assigned",
            code="owner_identity_not_registered",
        )
    return {"tenant_id": tenant_id, "owner_user_id": str(row["user_id"]), "status": "ACTIVE"}
