from __future__ import annotations

from decimal import Decimal
from typing import Any

from errors import AppError


def _plain(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: _plain(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_plain(item) for item in value]
    if isinstance(value, Decimal):
        if value % 1 == 0:
            return int(value)
        return float(value)
    return value


def _is_conditional_failure(error: Exception) -> bool:
    response = getattr(error, "response", None) or {}
    return response.get("Error", {}).get("Code") == "ConditionalCheckFailedException"


class AgentStore:
    def __init__(self, dynamodb_resource: Any, table_name: str) -> None:
        self._table = dynamodb_resource.Table(table_name)

    def put(self, item: dict[str, Any]) -> None:
        self._table.put_item(Item=item)

    def get(self, owner_id: str, agent_id: str) -> dict[str, Any] | None:
        response = self._table.get_item(Key={"ownerId": owner_id, "agentId": agent_id})
        item = response.get("Item")
        return _plain(item) if item else None

    def list_by_owner(self, owner_id: str, limit: int = 100) -> list[dict[str, Any]]:
        response = self._table.query(
            KeyConditionExpression="ownerId = :owner",
            ExpressionAttributeValues={":owner": owner_id},
            Limit=min(max(limit, 1), 200),
            ScanIndexForward=False,
        )
        return [_plain(item) for item in response.get("Items", [])]

    def update(self, owner_id: str, agent_id: str, fields: dict[str, Any]) -> dict[str, Any]:
        if not fields:
            existing = self.get(owner_id, agent_id)
            if existing is None:
                raise AppError(404, "not_found", "Agente no encontrado")
            return existing

        names: dict[str, str] = {}
        values: dict[str, Any] = {}
        parts: list[str] = []
        for index, (key, value) in enumerate(fields.items()):
            name = f"#f{index}"
            token = f":v{index}"
            names[name] = key
            values[token] = value
            parts.append(f"{name} = {token}")

        try:
            response = self._table.update_item(
                Key={"ownerId": owner_id, "agentId": agent_id},
                UpdateExpression="SET " + ", ".join(parts),
                ExpressionAttributeNames=names,
                ExpressionAttributeValues=values,
                ConditionExpression="attribute_exists(ownerId)",
                ReturnValues="ALL_NEW",
            )
        except Exception as error:
            if _is_conditional_failure(error):
                raise AppError(404, "not_found", "Agente no encontrado") from error
            raise
        return _plain(response["Attributes"])

    def delete(self, owner_id: str, agent_id: str) -> None:
        try:
            self._table.delete_item(
                Key={"ownerId": owner_id, "agentId": agent_id},
                ConditionExpression="attribute_exists(ownerId)",
            )
        except Exception as error:
            if _is_conditional_failure(error):
                raise AppError(404, "not_found", "Agente no encontrado") from error
            raise
