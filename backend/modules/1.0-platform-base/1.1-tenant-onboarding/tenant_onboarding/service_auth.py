"""IAM service authentication for installation-control routes only."""
import os
from uuid import UUID

from tenant_security.auth import AuthContext
from tenant_security.http import HttpError


def _assumed_role(user_arn: str) -> tuple[str, str, str] | None:
    parts = user_arn.split(":", 5)
    if len(parts) != 6 or parts[2] != "sts" or not parts[5].startswith("assumed-role/"):
        return None
    role_and_session = parts[5][len("assumed-role/"):].rsplit("/", 1)
    if len(role_and_session) != 2 or not all(role_and_session):
        return None
    return parts[1], parts[4], role_and_session[0]


def validate_iam_request(event) -> tuple[str, UUID]:
    expected = os.environ.get("CONTROL_PLANE_CALLER_ROLE_ARN", "").strip()
    if not expected:
        raise HttpError(503, "Control-plane identity unavailable")
    iam = event.get("requestContext", {}).get("authorizer", {}).get("iam", {})
    expected_parts = expected.split(":", 5)
    assumed = _assumed_role(str(iam.get("userArn", "")))
    if (len(expected_parts) != 6 or expected_parts[2] != "iam"
            or not expected_parts[5].startswith("role/")):
        raise HttpError(503, "Control-plane identity unavailable")
    if assumed is None:
        raise HttpError(403, "Control-plane caller denied")
    expected_role = expected_parts[5].removeprefix("role/").rsplit("/", 1)[-1]
    if assumed != (expected_parts[1], expected_parts[4], expected_role):
        raise HttpError(403, "Control-plane caller denied")
    headers = {key.lower(): value for key, value in (event.get("headers") or {}).items()}
    try:
        delegated_admin = UUID(str(headers.get("x-uonify-admin-id", "")))
    except (ValueError, TypeError, AttributeError):
        raise HttpError(400, "Delegated administrator is required", code="invalid_request") from None
    return expected, delegated_admin


def resolve_service_auth(conn, role_arn: str, tenant_id: UUID, delegated_admin: UUID) -> tuple[AuthContext, UUID]:
    row = conn.execute(
        """SELECT principal_id,actor_user_id FROM plataforma.resolve_control_plane_principal(%s,%s,%s)""",
        (role_arn, tenant_id, "installation.control"),
    ).fetchone()
    if not row:
        raise HttpError(403, "Control-plane tenant grant denied")
    auth = AuthContext(user_id=row["actor_user_id"], email=None, groups=frozenset(),
                       claims={"auth_type": "AWS_IAM", "delegated_admin_id": str(delegated_admin)})
    return auth, row["principal_id"]


def resolve_global_service_auth(conn, role_arn: str, delegated_admin: UUID) -> tuple[AuthContext, UUID]:
    row = conn.execute(
        "SELECT principal_id,actor_user_id FROM plataforma.resolve_global_control_plane_principal(%s,%s)",
        (role_arn, "customer.create"),
    ).fetchone()
    if not row:
        raise HttpError(403, "Control-plane customer creation denied")
    auth = AuthContext(user_id=row["actor_user_id"], email=None, groups=frozenset(),
                       claims={"auth_type": "AWS_IAM", "delegated_admin_id": str(delegated_admin),
                               "principal_id": str(row["principal_id"]),
                               "control_capability": "customer.create"})
    return auth, row["principal_id"]
