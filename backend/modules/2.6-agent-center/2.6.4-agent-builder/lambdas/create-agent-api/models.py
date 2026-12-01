from __future__ import annotations

import re
from typing import Any

from errors import AppError
from services.providers import PROVIDERS, get_provider

NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 _.-]{1,63}$")
STATUSES = {"draft", "ready", "active", "archived"}
AGENT_MODES = {"simple", "orchestrator"}


def _require_str(
    data: dict[str, Any],
    key: str,
    *,
    required: bool = True,
    max_len: int = 500,
) -> str | None:
    value = data.get(key)
    if value is None or value == "":
        if required:
            raise AppError(400, "validation_error", f"Campo requerido: {key}")
        return None
    if not isinstance(value, str):
        raise AppError(400, "validation_error", f"{key} debe ser texto")
    value = value.strip()
    if len(value) > max_len:
        raise AppError(400, "validation_error", f"{key} supera {max_len} caracteres")
    return value


def _as_list(value: Any, key: str) -> list[Any]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise AppError(400, "validation_error", f"{key} debe ser una lista")
    return value


def normalize_tools(raw: Any) -> list[dict[str, Any]]:
    tools: list[dict[str, Any]] = []
    for item in _as_list(raw, "tools"):
        if not isinstance(item, dict):
            raise AppError(400, "validation_error", "Cada tool debe ser un objeto")
        name = _require_str(item, "name", max_len=80)
        tools.append(
            {
                "name": name,
                "description": _require_str(item, "description", required=False, max_len=500) or "",
                "type": _require_str(item, "type", required=False, max_len=40) or "action_group",
                "schema": item.get("schema") if isinstance(item.get("schema"), dict) else {},
            }
        )
    return tools


def normalize_knowledge_bases(raw: Any) -> list[dict[str, Any]]:
    bases: list[dict[str, Any]] = []
    for item in _as_list(raw, "knowledgeBases"):
        if not isinstance(item, dict):
            raise AppError(400, "validation_error", "Cada knowledge base debe ser un objeto")
        bases.append(
            {
                "name": _require_str(item, "name", max_len=80),
                "source": _require_str(item, "source", required=False, max_len=500) or "",
                "description": _require_str(item, "description", required=False, max_len=500) or "",
            }
        )
    return bases


def normalize_connections(raw: Any) -> list[dict[str, Any]]:
    connections: list[dict[str, Any]] = []
    for item in _as_list(raw, "connections"):
        if not isinstance(item, dict):
            raise AppError(400, "validation_error", "Cada conexión debe ser un objeto")
        provider = _require_str(item, "provider", max_len=40)
        if provider not in PROVIDERS:
            raise AppError(400, "validation_error", f"Proveedor de conexión desconocido: {provider}")
        connections.append(
            {
                "provider": provider,
                "label": _require_str(item, "label", required=False, max_len=80) or provider,
                "externalId": _require_str(item, "externalId", required=False, max_len=120) or "",
                "status": _require_str(item, "status", required=False, max_len=40) or "pending",
            }
        )
    return connections


def validate_create(data: dict[str, Any]) -> dict[str, Any]:
    name = _require_str(data, "name", max_len=64)
    if not NAME_RE.match(name or ""):
        raise AppError(
            400,
            "validation_error",
            "name: usa letras, números, espacios, _ . - (2-64 chars)",
        )

    provider = _require_str(data, "provider", max_len=40) or "bedrock"
    provider_meta = get_provider(provider)
    if provider_meta is None:
        raise AppError(400, "validation_error", f"Proveedor no soportado: {provider}")

    model_id = _require_str(data, "modelId", required=False, max_len=120) or provider_meta["defaultModel"]
    allowed_models = {m["id"] for m in provider_meta["models"]}
    if model_id not in allowed_models:
        raise AppError(400, "validation_error", f"Modelo no válido para {provider}: {model_id}")

    status = _require_str(data, "status", required=False, max_len=20) or "draft"
    if status not in STATUSES:
        raise AppError(400, "validation_error", f"status inválido: {status}")

    memory = data.get("memory") if isinstance(data.get("memory"), dict) else {}
    guardrails = data.get("guardrails") if isinstance(data.get("guardrails"), dict) else {}
    approvals = data.get("approvals") if isinstance(data.get("approvals"), dict) else {}

    agent_mode = _require_str(data, "agentMode", required=False, max_len=20) or "simple"
    if agent_mode not in AGENT_MODES:
        raise AppError(400, "validation_error", f"agentMode inválido: {agent_mode}")

    return {
        "name": name,
        "description": _require_str(data, "description", required=False, max_len=1000) or "",
        "agentMode": agent_mode,
        "templateId": _require_str(data, "templateId", required=False, max_len=40) or "blank",
        "module": _require_str(data, "module", required=False, max_len=80) or "",
        "objective": _require_str(data, "objective", required=False, max_len=1000) or "",
        "provider": provider,
        "modelId": model_id,
        "instructions": _require_str(data, "instructions", required=False, max_len=20_000) or "",
        "tools": normalize_tools(data.get("tools")),
        "knowledgeBases": normalize_knowledge_bases(data.get("knowledgeBases")),
        "connections": normalize_connections(data.get("connections")),
        "memory": {
            "enabled": bool(memory.get("enabled", False)),
            "retentionDays": int(memory.get("retentionDays") or 30),
        },
        "guardrails": {
            "enabled": bool(guardrails.get("enabled", False)),
            "policyId": str(guardrails.get("policyId") or "").strip()[:120],
            "blockedTopics": [
                str(t).strip()[:80]
                for t in _as_list(guardrails.get("blockedTopics"), "blockedTopics")
                if str(t).strip()
            ][:20],
        },
        "approvals": {
            "requireHuman": bool(approvals.get("requireHuman", True)),
            "topics": [
                str(t).strip()[:80]
                for t in _as_list(approvals.get("topics"), "topics")
                if str(t).strip()
            ][:20],
        },
        "status": status,
        "stepCompleted": int(data.get("stepCompleted") or 0),
        "builderDraft": data.get("builderDraft") if isinstance(data.get("builderDraft"), dict) else {},
    }


def validate_update(data: dict[str, Any]) -> dict[str, Any]:
    allowed = {
        "name",
        "description",
        "agentMode",
        "templateId",
        "module",
        "objective",
        "provider",
        "modelId",
        "instructions",
        "tools",
        "knowledgeBases",
        "connections",
        "memory",
        "guardrails",
        "approvals",
        "status",
        "stepCompleted",
        "builderDraft",
    }
    unknown = set(data) - allowed
    if unknown:
        raise AppError(400, "validation_error", f"Campos no permitidos: {', '.join(sorted(unknown))}")

    probe = dict(data)
    if "name" not in probe:
        probe["name"] = "Temp Agent"
    if "provider" not in probe:
        probe["provider"] = "bedrock"
    full = validate_create(probe)

    result: dict[str, Any] = {}
    for key in data:
        result[key] = full[key]
    return result
