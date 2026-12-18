"""API Gateway v2 adapter for the canonical Orders capability."""
import json
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from tenant_security.auth import resolve_auth
from tenant_security.http import HttpError, api_response, parse_body

from .repository import OrdersRepository
from standard_serverless.http import standard_response, standard_error, parse_body_exact
from standard_serverless import StorageConflict, StorageNotActive

REQUIRED_CREATE = frozenset({"branch_id", "customer_id", "currency", "items", "customer_snapshot",
                             "delivery_snapshot", "payment_snapshot", "delivery_window_ref",
                             "delivery_method", "inventory_reservation_ref"})


def _header(event: dict[str, Any], name: str) -> str | None:
    headers = {key.lower(): value for key, value in (event.get("headers") or {}).items()}
    return headers.get(name.lower())


def _verified_claims(event: dict[str, Any]) -> dict[str, Any]:
    claims = event.get("requestContext", {}).get("authorizer", {}).get("jwt", {}).get("claims")
    if not isinstance(claims, dict) or not claims.get("iss") or not claims.get("sub"):
        raise HttpError(401, "Verified JWT claims are required", code="unauthorized")
    return claims


def _request(event: dict[str, Any], repository: OrdersRepository, body_parser=parse_body) -> tuple[int, Any]:
    request = event.get("requestContext", {}).get("http", {})
    method = request.get("method", event.get("httpMethod", "GET")).upper()
    params = event.get("pathParameters") or {}
    company_id, order_id, return_id = params.get("company_id"), params.get("order_id"), params.get("return_id")
    if not company_id:
        raise HttpError(400, "company_id is required", code="invalid_request")
    UUID(company_id)
    path = request.get("path", "")
    if method == "GET" and order_id and path.endswith("/returns"):
        UUID(order_id)
        return 200, {"items": repository.returns(company_id, order_id)}
    if method == "POST" and order_id and path.endswith("/returns"):
        UUID(order_id); payload = body_parser(event); key = _header(event, "idempotency-key")
        if (set(payload) != {"items", "reason"} or not isinstance(payload["items"], list)
                or not 1 <= len(payload["items"]) <= 100 or not isinstance(payload["reason"], str)
                or not 3 <= len(payload["reason"].strip()) <= 500 or not key or not 1 <= len(key) <= 128):
            raise HttpError(400, "A valid return request and Idempotency-Key are required", code="invalid_request")
        return 201, repository.request_return(company_id, order_id, payload, key)
    if method == "POST" and return_id and path.endswith("/decision"):
        UUID(return_id); payload = body_parser(event)
        if (set(payload) != {"version", "decision", "detail"} or type(payload["version"]) is not int
                or payload["version"] < 1 or payload["decision"] not in ("AUTHORIZED", "REJECTED")
                or not isinstance(payload["detail"], str) or not 3 <= len(payload["detail"].strip()) <= 500):
            raise HttpError(400, "A valid return decision is required", code="invalid_request")
        return 200, repository.decide_return(company_id, return_id, payload)
    if method == "POST" and return_id and path.endswith("/receipt"):
        UUID(return_id); payload = body_parser(event)
        if (set(payload) != {"version", "node_id", "items", "detail"} or type(payload["version"]) is not int
                or payload["version"] < 1 or not isinstance(payload["items"], list) or not payload["items"]
                or not isinstance(payload["detail"], str) or not 3 <= len(payload["detail"].strip()) <= 500):
            raise HttpError(400, "A valid physical return receipt is required", code="invalid_request")
        UUID(payload["node_id"])
        return 200, repository.receive_return(company_id, return_id, payload)
    if method == "POST" and return_id and path.endswith("/settlement"):
        UUID(return_id); payload = body_parser(event)
        required = {"version", "refund_reference", "credit_note_reference", "detail"}
        if (set(payload) != required or type(payload["version"]) is not int or payload["version"] < 1
                or any(not isinstance(payload[name], str) or not payload[name].strip() for name in required-{"version"})):
            raise HttpError(400, "Refund and credit note references are required", code="invalid_request")
        return 200, repository.settle_return(company_id, return_id, payload)
    if method == "GET" and order_id:
        UUID(order_id)
        return 200, repository.get(company_id, order_id)
    if method == "GET":
        query = event.get("queryStringParameters") or {}
        limit = int(query.get("limit", 25))
        if not 1 <= limit <= 100:
            raise HttpError(400, "limit must be between 1 and 100", code="invalid_request")
        after, after_id = query.get("after"), query.get("after_id")
        if bool(after) != bool(after_id):
            raise HttpError(400, "after and after_id must be provided together", code="invalid_request")
        if after_id:
            UUID(after_id)
        node_id = query.get("node_id")
        if node_id:
            UUID(node_id)
        if query.get("sort", "newest") not in ("newest", "oldest"):
            raise HttpError(400, "sort must be newest or oldest", code="invalid_request")
        filters = {"status": query.get("status"), "query": query.get("q"),
                   "payment": query.get("payment"), "date_from": query.get("date_from"),
                   "date_to": query.get("date_to"), "ascending": query.get("sort") == "oldest",
                   "after": after, "after_id": after_id, "node_id": node_id}
        return 200, repository.list(company_id, filters, limit)
    if method == "POST" and request.get("path", "").endswith("/bulk-transitions"):
        payload = body_parser(event)
        orders = payload.get("orders")
        if (not isinstance(orders, list) or not 1 <= len(orders) <= 50
                or any(not isinstance(item, dict) or set(item) != {"id", "version"} for item in orders)):
            raise HttpError(400, "orders must contain between 1 and 50 id/version pairs", code="invalid_request")
        for item in orders:
            UUID(item["id"])
            if type(item["version"]) is not int or item["version"] < 1:
                raise HttpError(400, "A positive integer version is required", code="invalid_request")
        command = {key: payload.get(key) for key in ("status", "reason", "detail")}
        if command["status"] not in ("CONFIRMED", "CANCELLED") or not isinstance(command["reason"], str) or not 1 <= len(command["reason"].strip()) <= 80:
            raise HttpError(400, "A valid bulk transition is required", code="invalid_request")
        if command["detail"] is not None and (not isinstance(command["detail"], str) or len(command["detail"]) > 500):
            raise HttpError(400, "Invalid transition detail", code="invalid_request")
        return 200, {"items": repository.bulk_transition(company_id, orders, command)}
    if method == "POST" and order_id and request.get("path", "").endswith("/notes"):
        UUID(order_id)
        payload = body_parser(event)
        key = _header(event, "idempotency-key")
        note = payload.get("note")
        if not isinstance(note, str) or not 1 <= len(note.strip()) <= 2000 or not key or not 1 <= len(key) <= 128:
            raise HttpError(400, "note and Idempotency-Key are required", code="invalid_request")
        return 201, repository.add_note(company_id, order_id, note, key)
    if method == "POST" and order_id and request.get("path", "").endswith("/address-corrections"):
        UUID(order_id)
        payload = body_parser(event)
        if set(payload) != {"version", "address", "latitude", "longitude", "reason"}:
            raise HttpError(400, "A complete address correction is required", code="invalid_request")
        if type(payload["version"]) is not int or payload["version"] < 1:
            raise HttpError(400, "A positive integer version is required", code="invalid_request")
        if (not isinstance(payload["address"], str) or not 5 <= len(payload["address"].strip()) <= 500
                or not isinstance(payload["reason"], str) or not 3 <= len(payload["reason"].strip()) <= 500
                or type(payload["latitude"]) not in (int, float, Decimal) or not -90 <= payload["latitude"] <= 90
                or type(payload["longitude"]) not in (int, float, Decimal) or not -180 <= payload["longitude"] <= 180):
            raise HttpError(400, "Invalid address correction", code="invalid_request")
        return 200, repository.correct_address(company_id, order_id, payload)
    if method == "POST" and order_id and request.get("path", "").endswith("/pickup-completion"):
        UUID(order_id)
        payload = body_parser(event)
        if (set(payload) != {"version", "received_by", "document_hint"}
                or type(payload["version"]) is not int or payload["version"] < 1
                or not isinstance(payload["received_by"], str)
                or not 2 <= len(payload["received_by"].strip()) <= 120
                or not isinstance(payload["document_hint"], str)
                or len(payload["document_hint"].strip()) > 40):
            raise HttpError(400, "Valid pickup recipient evidence is required", code="invalid_request")
        evidence = {"received_by": payload["received_by"].strip(),
                    "document_hint": payload["document_hint"].strip() or None}
        return 200, repository.complete_pickup(company_id, order_id, payload["version"], evidence)
    if method == "POST" and order_id and request.get("path", "").endswith("/transitions"):
        UUID(order_id)
        payload = body_parser(event)
        if not {"version", "status", "reason"} <= payload.keys():
            raise HttpError(400, "version, status and reason are required", code="invalid_request")
        if type(payload["version"]) is not int or payload["version"] < 1:
            raise HttpError(400, "A positive integer version is required", code="invalid_request")
        if not isinstance(payload["reason"], str) or not 1 <= len(payload["reason"].strip()) <= 80:
            raise HttpError(400, "A valid confirmation reason is required", code="invalid_request")
        if payload.get("detail") is not None and (not isinstance(payload["detail"], str) or len(payload["detail"]) > 500):
            raise HttpError(400, "Invalid confirmation detail", code="invalid_request")
        key = _header(event, "idempotency-key")
        if key is not None and not 1 <= len(key) <= 100:
            raise HttpError(400, "Invalid Idempotency-Key", code="invalid_request")
        if "return_items" in payload:
            items = payload["return_items"]
            if (payload["status"] != "CANCELLED" or payload["reason"] != "FAILED_DELIVERY_RETURN_RECEIVED"
                    or not key or not isinstance(items, list) or not 1 <= len(items) <= 100):
                raise HttpError(400, "Indica las cantidades y la evidencia de recepción.", code="invalid_return_receipt")
        if "payment_review" in payload and (payload["payment_review"] is not True or payload["status"] != "CONFIRMED"
                or payload["reason"] != "PAYMENT_VALIDATED" or not key
                or not isinstance(payload.get("detail"), str) or not 3 <= len(payload["detail"].strip()) <= 300):
            raise HttpError(400, "Explicit payment review evidence is required", code="invalid_request")
        payload["_idempotency_key"] = key
        return 200, repository.transition(company_id, order_id, payload)
    if method == "POST" and not order_id:
        payload = body_parser(event)
        missing = REQUIRED_CREATE - payload.keys()
        key = _header(event, "idempotency-key")
        if missing or not key or not 1 <= len(key) <= 128:
            raise HttpError(400, "Required order fields and Idempotency-Key are required", code="invalid_request")
        return 201, repository.create(company_id, payload, key)
    raise HttpError(404, "Route not found", code="not_found")


def _sql_error(error: Exception) -> HttpError:
    state = getattr(error, "sqlstate", None)
    message = getattr(getattr(error, "diag", None), "message_primary", None)
    if state == "22023" and message == "Explicit exchange rate, date and source required":
        return HttpError(400, "Para confirmar este pedido se requiere una tasa de cambio, su fecha y su fuente.",
                         code="exchange_rate_required")
    if state == "23514" and message == "Physical return required before cancelling failed delivery":
        return HttpError(409, "La mercadería de la entrega fallida debe volver al nodo antes de cancelar.",
                         code="physical_return_required")
    if state == "23514" and message == "Failed delivery receipt exceeds remaining quantities":
        return HttpError(409, "Las cantidades superan lo que queda pendiente de registrar.",
                         code="invalid_return_quantities")
    if state == "23514" and message == "Only the recorded return quantities may close this order":
        return HttpError(409, "Quedan unidades pendientes de este retorno.", code="physical_return_required")
    mapping = {"22023": (400, "invalid_request"), "22P02": (400, "invalid_request"),
               "22007": (400, "invalid_request"), "22008": (400, "invalid_request"), "23514": (409, "invalid_transition"),
               "23505": (409, "idempotency_conflict"), "40001": (409, "stale_version"),
               "42501": (403, "forbidden"), "P0002": (404, "not_found")}
    status, code = mapping.get(state, (500, "internal_error"))
    return HttpError(status, "Order request could not be completed", code=code)


def _operation(event: dict[str, Any]) -> str:
    request = event.get("requestContext", {}).get("http", {})
    path = request.get("path", "")
    if request.get("method", "GET") == "GET":
        return "operations.orders.read"
    if path.endswith("/notes"):
        return "operations.orders.notes.create"
    if path.endswith("/address-corrections"):
        return "operations.orders.address.correct"
    if path.endswith("/pickup-completion"):
        return "operations.orders.pickup.complete"
    if path.endswith("/returns"):
        return "operations.returns.request"
    if path.endswith("/decision"):
        return "operations.returns.authorize"
    if path.endswith("/receipt"):
        return "catalog.inventory.returns.receive"
    if path.endswith("/settlement"):
        return "administration.returns.settle"
    if path.endswith("/bulk-transitions"):
        return "operations.orders.transition"
    if not (event.get("pathParameters") or {}).get("order_id"):
        return "operations.orders.create"
    return "operations.orders.transition"


def lambda_handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    from standard_serverless.probe import storage_probe
    probe = storage_probe(event, context)
    if probe is not None:
        return probe
    from tenant_security.db import db_connection
    from .storage import repository_for

    correlation_id = _header(event, "x-correlation-id") or str(uuid4())
    try:
        claims = _verified_claims(event)
        tenant_id = _header(event, "x-tenant-id")
        if not tenant_id:
            raise HttpError(400, "X-Tenant-Id is required", code="invalid_request")
        UUID(tenant_id)
        operation = _operation(event)
        with db_connection(tenant_id=tenant_id, correlation_id=correlation_id, operation=operation) as connection:
            auth = resolve_auth(event, connection, verified_claims=claims)
            connection.execute("SELECT set_config('app.current_user_id',%s,true)", (str(auth.user_id),))
            company = (event.get('pathParameters') or {}).get('company_id')
            UUID(company or '')
            repository, standard = repository_for(connection, auth.user_id, tenant_id, company, correlation_id)
            status, body = _request(event, repository, parse_body_exact if standard else parse_body)
        return standard_response(status, body) if standard else api_response(status, body)
    except (PermissionError, StorageConflict, StorageNotActive) as error:
        return standard_error(error, correlation_id)
    except HttpError as error:
        return api_response(error.status, {"error": {"code": error.code, "message": error.message}, "correlation_id": correlation_id})
    except (ValueError, TypeError):
        return api_response(400, {"error": {"code": "invalid_request", "message": "Invalid request values"}, "correlation_id": correlation_id})
    except Exception as error:
        mapped = _sql_error(error)
        if mapped.status in (403, 500):
            print(json.dumps({"level": "error", "correlation_id": correlation_id,
                              "path": event.get("requestContext", {}).get("http", {}).get("path"),
                              "error_type": type(error).__name__, "sqlstate": getattr(error, "sqlstate", None),
                              "message": getattr(getattr(error, "diag", None), "message_primary", None)}))
        return api_response(mapped.status, {"error": {"code": mapped.code, "message": mapped.message}, "correlation_id": correlation_id})
