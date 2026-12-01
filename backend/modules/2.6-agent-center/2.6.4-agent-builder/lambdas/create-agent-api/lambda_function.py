from __future__ import annotations

from typing import Any

import boto3

from api import (
    error_response,
    json_body,
    json_response,
    options_response,
    owner_from_event,
    path_param,
    route_key,
)
from config import default_owner, table_name
from errors import AppError
from services.agents import AgentService
from services.providers import catalog
from store import AgentStore

_service: AgentService | None = None


def _get_service() -> AgentService:
    global _service
    if _service is None:
        dynamodb = boto3.resource("dynamodb")
        _service = AgentService(AgentStore(dynamodb, table_name()))
    return _service


def lambda_handler(event: dict[str, Any], _context: Any) -> dict[str, Any]:
    try:
        key = route_key(event)
        if key.startswith("OPTIONS "):
            return options_response(event)

        if key in ("GET /", "GET /health"):
            return json_response(
                200,
                {
                    "ok": True,
                    "service": "mastererp-create-agent",
                    "routes": [
                        "GET /health",
                        "GET /catalog",
                        "GET /agents",
                        "POST /agents",
                        "GET /agents/{agentId}",
                        "PUT /agents/{agentId}",
                        "DELETE /agents/{agentId}",
                        "POST /agents/{agentId}/status",
                    ],
                },
                event,
            )

        if key == "GET /catalog":
            return json_response(200, catalog(), event)

        owner = owner_from_event(event, default_owner())
        service = _get_service()

        if key == "GET /agents":
            return json_response(200, {"agents": service.list(owner)}, event)

        if key == "POST /agents":
            created = service.create(owner, json_body(event))
            return json_response(201, {"agent": created}, event)

        agent_id = path_param(event, "agentId")

        if key == "GET /agents/{agentId}":
            return json_response(200, {"agent": service.get(owner, agent_id)}, event)

        if key == "PUT /agents/{agentId}":
            updated = service.update(owner, agent_id, json_body(event))
            return json_response(200, {"agent": updated}, event)

        if key == "DELETE /agents/{agentId}":
            service.delete(owner, agent_id)
            return json_response(200, {"deleted": True, "agentId": agent_id}, event)

        if key == "POST /agents/{agentId}/status":
            body = json_body(event)
            status = body.get("status")
            if not isinstance(status, str) or not status.strip():
                raise AppError(400, "validation_error", "status es requerido")
            updated = service.set_status(owner, agent_id, status.strip())
            return json_response(200, {"agent": updated}, event)

        raise AppError(404, "route_not_found", f"Ruta no encontrada: {key}")
    except AppError as error:
        return error_response(error, event)
    except RuntimeError as error:
        return error_response(AppError(500, "config_error", str(error)), event)
    except Exception:
        return error_response(AppError(500, "internal_error", "Error interno"), event)
