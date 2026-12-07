from __future__ import annotations

import os


def table_name() -> str:
    value = os.environ.get("AGENTS_TABLE", "").strip()
    if not value:
        raise RuntimeError("AGENTS_TABLE is required")
    return value


def cors_origins() -> list[str]:
    raw = os.environ.get("CORS_ALLOWED_ORIGINS", "").strip()
    if not raw:
        return []
    return [origin.strip() for origin in raw.split(",") if origin.strip()]


def default_owner() -> str:
    return os.environ.get("DEFAULT_OWNER", "local-user").strip() or "local-user"
