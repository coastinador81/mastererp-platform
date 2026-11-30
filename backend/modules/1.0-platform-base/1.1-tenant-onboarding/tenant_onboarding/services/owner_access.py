"""Assign an already verified MasterERP identity to an existing tenant."""
from uuid import UUID

from tenant_security.http import HttpError


def assign_owner(conn, tenant_id: str, payload: dict) -> dict:
    email = str(payload.get("email") or "").strip().lower()
    if not email or "@" not in email or len(email) > 254:
        raise HttpError(400, "A valid owner email is required", code="invalid_owner_email")
    conn.execute("SELECT set_config('app.current_operation','customer.owner.assign',true)")
    row = conn.execute(
        "SELECT plataforma.assign_verified_tenant_owner(%s,%s) AS user_id",
        (UUID(tenant_id), email),
    ).fetchone()
    if not row or not row["user_id"]:
        raise HttpError(
            409,
            "The owner must sign in to MasterERP before access can be assigned",
            code="owner_identity_not_registered",
        )
    return {"tenant_id": tenant_id, "owner_user_id": str(row["user_id"]), "status": "ACTIVE"}
