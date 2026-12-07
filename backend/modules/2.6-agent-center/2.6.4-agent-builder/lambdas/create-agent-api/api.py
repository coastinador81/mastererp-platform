from __future__ import annotations

import base64
import binascii
import json
from typing import Any

from config import cors_origins
from errors import AppError

MAX_BODY_BYTES = 256_000
SECURITY_HEADERS = {
    "Cache-Control": "no-store",
    "Pragma": "no-cache",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}


def _cors_headers(event: dict[str, Any] | None = None) -> dict[str, str]:
    allowed = cors_origins()
    if not allowed:
        return {}
    origin = ""
    if event:
        headers = event.get("headers") or {}
        origin = headers.get("origin") or headers.get("Origin") or ""
    if origin and origin in allowed:
        return {
            "Access-Control-Allow-Origin": origin,
            "Access-Control-Allow-Headers": "content-type,authorization",
            "Access-Control-Allow-Methods": "GET,POST,PUT,PATCH,DELETE,OPTIONS",
            "Vary": "Origin",
        }
    if len(allowed) == 1:
        return {
            "Access-Control-Allow-Origin": allowed[0],
            "Access-Control-Allow-Headers": "content-type,authorization",
            "Access-Control-Allow-Methods": "GET,POST,PUT,PATCH,DELETE,OPTIONS",
        }
    return {}


def json_response(status: int, body: Any, event: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "statusCode": status,
        "headers": {
            "Content-Type": "application/json; charset=utf-8",
            **SECURITY_HEADERS,
            **_cors_headers(event),
        },
        "body": json.dumps(body, ensure_ascii=False, separators=(",", ":")),
    }


def error_response(error: AppError, event: dict[str, Any] | None = None) -> dict[str, Any]:
    return json_response(
        error.status,
        {"error": error.code, "message": error.message},
        event,
    )


def options_response(event: dict[str, Any]) -> dict[str, Any]:
    return {
        "statusCode": 204,
        "headers": {**SECURITY_HEADERS, **_cors_headers(event)},
        "body": "",
    }


def _http_method(event: dict[str, Any]) -> str:
    http = ((event.get("requestContext") or {}).get("http") or {})
    method = http.get("method") or event.get("httpMethod") or ""
    return str(method).upper()


def _raw_path(event: dict[str, Any]) -> str:
    path = event.get("rawPath") or event.get("path") or ""
    http = ((event.get("requestContext") or {}).get("http") or {})
    if not path:
        path = http.get("path") or ""
    path = str(path).split("?")[0]
    if len(path) > 1 and path.endswith("/"):
        path = path[:-1]
    return path or "/"


def route_key(event: dict[str, Any]) -> str:
    key = str(event.get("routeKey") or "").strip()
    if key and key != "$default":
        return key

    method = _http_method(event)
    path = _raw_path(event)
    if method == "OPTIONS":
        return f"OPTIONS {path}"

    parts = [p for p in path.split("/") if p]
    if method == "GET" and path in ("/", "/health"):
        return f"GET {path}" if path == "/" else "GET /health"
    if method == "GET" and path == "/catalog":
        return "GET /catalog"
    if method == "GET" and path == "/agents":
        return "GET /agents"
    if method == "POST" and path == "/agents":
        return "POST /agents"
    if len(parts) == 2 and parts[0] == "agents":
        return f"{method} /agents/{{agentId}}"
    if len(parts) == 3 and parts[0] == "agents" and parts[2] == "status":
        return f"{method} /agents/{{agentId}}/status"
    return f"{method} {path}"


def path_param(event: dict[str, Any], name: str) -> str:
    params = event.get("pathParameters") or {}
    value = params.get(name)
    if value:
        return str(value)
    if name == "agentId":
        parts = [p for p in _raw_path(event).split("/") if p]
        if len(parts) >= 2 and parts[0] == "agents":
            return parts[1]
    return ""


def query_params(event: dict[str, Any]) -> dict[str, str]:
    return dict(event.get("queryStringParameters") or {})


def json_body(event: dict[str, Any]) -> dict[str, Any]:
    raw = event.get("body") or ""
    if event.get("isBase64Encoded"):
        try:
            raw = base64.b64decode(raw, validate=True).decode("utf-8")
        except (binascii.Error, UnicodeDecodeError) as exc:
            raise AppError(400, "invalid_body", "Body base64 inválido") from exc
    if len(raw.encode("utf-8")) > MAX_BODY_BYTES:
        raise AppError(413, "body_too_large", "Body demasiado grande")
    if not raw:
        return {}
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise AppError(400, "invalid_json", "JSON inválido") from exc
    if not isinstance(data, dict):
        raise AppError(400, "invalid_json", "El body debe ser un objeto JSON")
    return data


def owner_from_event(event: dict[str, Any], fallback: str) -> str:
    claims = (
        ((event.get("requestContext") or {}).get("authorizer") or {}).get("jwt") or {}
    ).get("claims") or {}
    for key in ("sub", "username", "email", "cognito:username"):
        value = claims.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return fallback
