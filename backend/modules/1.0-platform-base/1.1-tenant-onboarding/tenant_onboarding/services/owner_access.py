"""Verify a confirmed Cognito owner and assign it to an existing tenant."""
import os
from uuid import UUID

import boto3
from botocore.exceptions import ClientError
from tenant_security.http import HttpError


def _confirmed_identity(email: str) -> tuple[str, str]:
    pool = os.environ.get("COGNITO_USER_POOL_ID")
    issuer = os.environ.get("COGNITO_ISSUER")
    if not pool or not issuer:
        raise HttpError(503, "Identity configuration unavailable", code="identity_not_configured")
    try:
        user = boto3.client("cognito-idp").admin_get_user(UserPoolId=pool, Username=email)
    except ClientError as error:
        if error.response.get("Error", {}).get("Code") != "UserNotFoundException":
            raise HttpError(503, "Identity verification unavailable",
                            code="identity_verification_unavailable") from None
        raise HttpError(409, "The owner must sign in before access can be assigned",
                        code="owner_identity_not_registered") from None
    attributes = {item["Name"]: item["Value"] for item in user.get("UserAttributes", [])}
    if (user.get("UserStatus") != "CONFIRMED" or attributes.get("email", "").lower() != email
            or attributes.get("email_verified") != "true" or not attributes.get("sub")):
        raise HttpError(409, "The owner must complete the first sign in",
                        code="owner_identity_not_registered")
    return issuer, attributes["sub"]


def assign_owner(conn, tenant_id: str, payload: dict) -> dict:
    email = str(payload.get("email") or "").strip().lower()
    if not email or "@" not in email or len(email) > 254:
        raise HttpError(400, "A valid owner email is required", code="invalid_owner_email")
    issuer, subject = _confirmed_identity(email)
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
