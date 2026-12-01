from __future__ import annotations

from typing import Any

PROVIDERS: dict[str, dict[str, Any]] = {
    "bedrock": {
        "id": "bedrock",
        "name": "Amazon Bedrock",
        "description": "Foundation models y agentes en AWS.",
        "defaultModel": "anthropic.claude-3-5-sonnet-20241022-v2:0",
        "models": [
            {"id": "anthropic.claude-3-5-sonnet-20241022-v2:0", "label": "Claude 3.5 Sonnet v2"},
            {"id": "anthropic.claude-3-haiku-20240307-v1:0", "label": "Claude 3 Haiku"},
            {"id": "amazon.nova-pro-v1:0", "label": "Amazon Nova Pro"},
            {"id": "amazon.nova-lite-v1:0", "label": "Amazon Nova Lite"},
        ],
        "supports": ["tools", "knowledgeBases", "guardrails", "memory"],
    },
    "openai": {
        "id": "openai",
        "name": "OpenAI",
        "description": "Assistants / Responses API.",
        "defaultModel": "gpt-4.1",
        "models": [
            {"id": "gpt-4.1", "label": "GPT-4.1"},
            {"id": "gpt-4.1-mini", "label": "GPT-4.1 Mini"},
            {"id": "o4-mini", "label": "o4-mini"},
        ],
        "supports": ["tools", "knowledgeBases", "memory"],
    },
    "anthropic": {
        "id": "anthropic",
        "name": "Anthropic API",
        "description": "Claude vía API de Anthropic.",
        "defaultModel": "claude-sonnet-4-20250514",
        "models": [
            {"id": "claude-sonnet-4-20250514", "label": "Claude Sonnet 4"},
            {"id": "claude-haiku-4-5-20251001", "label": "Claude Haiku 4.5"},
        ],
        "supports": ["tools", "memory"],
    },
    "cursor": {
        "id": "cursor",
        "name": "Cursor Agent SDK",
        "description": "Agentes con Agent SDK / BDK.",
        "defaultModel": "grok-4.7",
        "models": [
            {"id": "grok-4.7", "label": "Grok 4.7"},
            {"id": "composer-2", "label": "Composer 2"},
        ],
        "supports": ["tools", "skills", "channels"],
    },
    "google": {
        "id": "google",
        "name": "Google Connector",
        "description": "Gmail / Drive vía conector MasterERP.",
        "defaultModel": "gemini-placeholder",
        "models": [{"id": "gemini-placeholder", "label": "Vía conector"}],
        "supports": ["tools"],
    },
}

WIZARD_STEPS = [
    {"id": 1, "key": "details", "title": "Detalles del agente", "description": "Nombre, descripción y modo."},
    {"id": 2, "key": "provider", "title": "Proveedor y modelo", "description": "Dónde vive el agente y qué modelo usa."},
    {"id": 3, "key": "instructions", "title": "Instrucciones", "description": "Comportamiento del agente."},
    {"id": 4, "key": "tools", "title": "Herramientas", "description": "Action groups, APIs y tools."},
    {"id": 5, "key": "knowledge", "title": "Bases de conocimiento", "description": "Fuentes asociadas."},
    {"id": 6, "key": "memory", "title": "Memoria y guardrails", "description": "Retención y políticas."},
    {"id": 7, "key": "connections", "title": "Conexiones", "description": "Proveedores externos."},
    {"id": 8, "key": "review", "title": "Revisar y crear", "description": "Confirma y guarda."},
]


def get_provider(provider_id: str) -> dict[str, Any] | None:
    return PROVIDERS.get(provider_id)


def list_providers() -> list[dict[str, Any]]:
    return list(PROVIDERS.values())


def catalog() -> dict[str, Any]:
    return {"providers": list_providers(), "steps": WIZARD_STEPS}
