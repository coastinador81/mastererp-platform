from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from errors import AppError
from models import validate_create, validate_update
from store import AgentStore


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _public(item: dict[str, Any]) -> dict[str, Any]:
    return {
        "agentId": item["agentId"],
        "ownerId": item["ownerId"],
        "name": item.get("name", ""),
        "description": item.get("description", ""),
        "agentMode": item.get("agentMode", "simple"),
        "templateId": item.get("templateId", "blank"),
        "module": item.get("module", ""),
        "objective": item.get("objective", ""),
        "provider": item.get("provider", ""),
        "modelId": item.get("modelId", ""),
        "instructions": item.get("instructions", ""),
        "tools": item.get("tools") or [],
        "knowledgeBases": item.get("knowledgeBases") or [],
        "connections": item.get("connections") or [],
        "memory": item.get("memory") or {"enabled": False, "retentionDays": 30},
        "guardrails": item.get("guardrails")
        or {"enabled": False, "policyId": "", "blockedTopics": []},
        "approvals": item.get("approvals") or {"requireHuman": True, "topics": []},
        "status": item.get("status", "draft"),
        "stepCompleted": int(item.get("stepCompleted") or 0),
        "builderDraft": item.get("builderDraft") or {},
        "createdAt": item.get("createdAt", ""),
        "updatedAt": item.get("updatedAt", ""),
    }


class AgentService:
    def __init__(self, store: AgentStore) -> None:
        self._store = store

    def list(self, owner_id: str) -> list[dict[str, Any]]:
        items = self._store.list_by_owner(owner_id)
        items.sort(key=lambda row: row.get("updatedAt") or "", reverse=True)
        return [_public(item) for item in items]

    def get(self, owner_id: str, agent_id: str) -> dict[str, Any]:
        item = self._store.get(owner_id, agent_id)
        if item is None:
            raise AppError(404, "not_found", "Agente no encontrado")
        return _public(item)

    def create(self, owner_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        data = validate_create(payload)
        now = _now()
        agent_id = str(uuid.uuid4())
        item = {
            "ownerId": owner_id,
            "agentId": agent_id,
            "createdAt": now,
            "updatedAt": now,
            **data,
        }
        self._store.put(item)
        return _public(item)

    def update(self, owner_id: str, agent_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        existing = self._store.get(owner_id, agent_id)
        if existing is None:
            raise AppError(404, "not_found", "Agente no encontrado")

        patch = validate_update(payload)
        merged = {**existing, **patch, "updatedAt": _now()}
        probe = {
            k: v
            for k, v in merged.items()
            if k not in {"ownerId", "agentId", "createdAt", "updatedAt"}
        }
        validated = validate_create(probe)
        fields = {**validated, "updatedAt": merged["updatedAt"]}
        updated = self._store.update(owner_id, agent_id, fields)
        return _public(updated)

    def delete(self, owner_id: str, agent_id: str) -> None:
        self._store.delete(owner_id, agent_id)

    def set_status(self, owner_id: str, agent_id: str, status: str) -> dict[str, Any]:
        return self.update(owner_id, agent_id, {"status": status})
