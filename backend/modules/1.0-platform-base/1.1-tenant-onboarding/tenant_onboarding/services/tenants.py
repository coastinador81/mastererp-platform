import re
from typing import Any
from uuid import UUID

from tenant_security.http import HttpError


_SLUG_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,62}[a-z0-9])?$")


def create_tenant(conn, auth, payload: dict[str, Any]) -> dict[str, Any]:
    if (not auth.can_create_tenant()
            and auth.claims.get("control_capability") != "customer.create"):
        raise HttpError(403, "Not authorized to create tenants", code="tenant.create.forbidden")

    code = str(payload.get("code", "")).strip()
    slug = str(payload.get("slug", "")).strip().lower()
    name = str(payload.get("name", "")).strip()
    tenant_type = str(payload.get("tenant_type", "individual")).strip()
    idempotency_key = payload.get("idempotency_key")
    locale = payload.get('locale')
    country = payload.get('country_code')
    timezone = payload.get('timezone')
    if (locale is not None and (not isinstance(locale, str) or not re.fullmatch(r'[a-z]{2}-[A-Z]{2}', locale))
            or country is not None and (not isinstance(country, str) or not re.fullmatch(r'[A-Z]{2}', country))
            or timezone is not None and (not isinstance(timezone, str) or not 1 <= len(timezone) <= 60)):
        raise HttpError(400, 'Invalid tenant language or region', code='invalid_tenant_locale')

    if not code or not slug or not name:
        raise HttpError(400, "code, slug and name are required")
    if tenant_type not in ("individual", "business", "group"):
        raise HttpError(400, "Invalid tenant_type")
    if not _SLUG_RE.match(slug):
        raise HttpError(400, "Invalid slug format")

    row = conn.execute(
        """
        SELECT plataforma.create_tenant_with_owner(%s, %s, %s, %s, %s, %s) AS tenant_id
        """,
        (code, slug, name, tenant_type, auth.user_id, idempotency_key),
    ).fetchone()
    tenant_id = row["tenant_id"]
    # The tenant row is protected by RLS. Bind the freshly created (or replayed)
    # tenant before reading it back; otherwise a global control-plane caller sees None.
    conn.execute("SELECT set_config('app.current_tenant_id', %s, true)", (str(tenant_id),))
    if locale is not None:
        # Only a row created in this transaction can receive its initial locale.
        # An idempotent retry must not reset a tenant's later preferences.
        conn.execute('''UPDATE plataforma.tenants
            SET default_locale=%s, default_country_code=COALESCE(%s,default_country_code),
                default_timezone=COALESCE(%s,default_timezone)
            WHERE id=%s AND created_at=transaction_timestamp() AND default_locale='es' ''',
            (locale, country, timezone, tenant_id))
    tenant = conn.execute(
        "SELECT id, code, slug, name, tenant_type, status, settings, default_locale FROM plataforma.tenants WHERE id = %s",
        (tenant_id,),
    ).fetchone()
    return {"tenant": tenant}


def get_tenant_config(conn, auth, tenant_id: UUID) -> dict[str, Any]:
    tenant = conn.execute(
        "SELECT id, code, slug, name, tenant_type, status, settings, metadata, default_locale FROM plataforma.tenants WHERE id = %s",
        (tenant_id,),
    ).fetchone()
    if not tenant:
        raise HttpError(404, "Tenant not found")
    return {"config": tenant}


def patch_tenant_config(conn, auth, tenant_id: UUID, payload: dict[str, Any]) -> dict[str, Any]:
    settings = payload.get("settings")
    metadata = payload.get("metadata")
    if settings is None and metadata is None:
        raise HttpError(400, "Nothing to update")
    tenant = conn.execute(
        """
        UPDATE plataforma.tenants
        SET settings = COALESCE(%s, settings),
            metadata = COALESCE(%s, metadata)
        WHERE id = %s
        RETURNING id, code, slug, name, tenant_type, status, settings, metadata
        """,
        (settings, metadata, tenant_id),
    ).fetchone()
    if not tenant:
        raise HttpError(404, "Tenant not found")
    return {"config": tenant}
