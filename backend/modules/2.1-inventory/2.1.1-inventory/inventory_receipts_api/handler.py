from typing import Any
from uuid import UUID, uuid4

from tenant_security.auth import resolve_auth
from tenant_security.http import HttpError, api_response, parse_body
from .repository import InventoryReceiptsRepository


def _header(event, name):
    return {key.lower(): value for key, value in (event.get("headers") or {}).items()}.get(name.lower())


def _claims(event):
    claims = event.get("requestContext", {}).get("authorizer", {}).get("jwt", {}).get("claims")
    if not isinstance(claims, dict) or not claims.get("iss") or not claims.get("sub"):
        raise HttpError(401, "Verified JWT claims are required", code="unauthorized")
    return claims


def _parse_uuid(value):
    try:
        return str(UUID(value))
    except (ValueError, TypeError, AttributeError):
        raise HttpError(400, "Invalid request values", code="invalid_request") from None


def _validation(order, *, detail=False):
    reasons = []
    if order.get("clase") != "orden_compra":
        reasons.append({"code": "not_purchase_order", "message": "El documento no es una orden de compra."})
    status = (order.get("estado") or "").strip().lower()
    if status in {"borrador", "draft"}:
        reasons.append({"code": "draft_not_issued", "message": "La orden sigue en borrador y todavía no ha sido enviada por Compras."})
    elif status not in {"enviada", "enviado", "issued", "sent"}:
        reasons.append({"code": "receipt_state_undefined", "message": "El contrato de Compras aún no define estados habilitados para recepción."})
    if not order.get("proveedor_id"):
        reasons.append({"code": "supplier_missing", "message": "La orden no tiene proveedor asociado."})
    if detail:
        lines = order.get("lineas")
        if not isinstance(lines, list) or not lines:
            reasons.append({"code": "lines_missing", "message": "La orden no tiene líneas de productos."})
        elif any(not line.get("product_id") for line in lines):
            reasons.append({"code": "catalog_product_missing", "message": "Una o más líneas no están vinculadas a un producto de Catálogo."})
        reasons.append({"code": "receipt_tracking_missing", "message": "Inventario registra el avance de estado, pero aún no registra las cantidades recibidas por producto."})
    record_valid = bool(
        order.get("id") and order.get("company_id") and order.get("clase") == "orden_compra"
        and order.get("proveedor_id") and order.get("fecha")
    )
    return {"record_valid": record_valid, "receipt_eligible": record_valid and not reasons, "reasons": reasons}


def _safe_order(order, *, detail=False, receipt_state=None):
    finance_status = order.get("estado")
    receipt_state = receipt_state or {"status": finance_status, "version": 0}
    result = {
        "id": order.get("id"),
        "company_id": order.get("company_id"),
        "number": order.get("numero"),
        "date": order.get("fecha"),
        "supplier_id": order.get("proveedor_id"),
        "supplier": order.get("proveedor"),
        "status": receipt_state.get("status") or finance_status,
        "receipt_status": receipt_state.get("status") or finance_status,
        "purchase_status": finance_status,
        "receipt_version": receipt_state.get("version", 0),
        "origin": order.get("origen"),
        "node_id": order.get("nodo_id"),
        "node": order.get("nodo"),
        "currency": order.get("moneda"),
        "base_currency": order.get("moneda_base"),
        "total": order.get("total"),
        "total_base": order.get("total_base"),
        "receipt_validation": _validation(order, detail=detail),
    }
    if detail:
        result["lines"] = [
            {
                "product_id": line.get("product_id"),
                "description": line.get("descripcion"),
                "quantity_ordered": line.get("cantidad"),
                "unit_price": line.get("precio_unitario"),
                "line_total": line.get("total"),
            }
            for line in order.get("lineas", [])
        ]
    return result


def _request(event, repository):
    http = event.get("requestContext", {}).get("http", {})
    method = http.get("method", event.get("httpMethod", "GET")).upper()
    params = event.get("pathParameters") or {}
    company_id = _parse_uuid(params.get("company_id"))
    order_id = params.get("purchase_order_id")
    query = event.get("queryStringParameters") or {}
    if method == "PATCH" and order_id:
        if query:
            raise HttpError(400, "Invalid request values", code="invalid_request")
        body = parse_body(event)
        if set(body) != {"status", "version"} or body.get("status") not in {"aprobado", "enviado", "transito", "recepcion", "recibida", "completado"}:
            raise HttpError(400, "Invalid receipt status", code="invalid_request")
        version = body.get("version")
        if type(version) is not int or not 0 <= version < 9223372036854775807:
            raise HttpError(400, "Invalid receipt version", code="invalid_request")
        order = repository.get_order(company_id, _parse_uuid(order_id))
        finance_status = (order.get("estado") or "").strip().lower()
        if order.get("clase") != "orden_compra" or finance_status in {"borrador", "draft"}:
            raise HttpError(409, "Only issued purchase orders can be updated for receipt", code="invalid_state")
        current = repository.get_receipt_state(company_id, order_id, finance_status)
        result = repository.update_receipt_status(company_id, order_id, current["status"], body["status"], version)
        return 200, {"item": _safe_order(order, detail=True, receipt_state=result)}
    if method != "GET":
        raise HttpError(404, "Route not found", code="not_found")
    if order_id:
        if query:
            raise HttpError(400, "Invalid request values", code="invalid_request")
        order = repository.get_order(company_id, _parse_uuid(order_id))
        receipt_state = repository.get_receipt_state(company_id, order_id, order.get("estado"))
        return 200, {"item": _safe_order(order, detail=True, receipt_state=receipt_state)}
    if set(query) - {"limit", "after"}:
        raise HttpError(400, "Invalid request values", code="invalid_request")
    try:
        limit = int(query.get("limit", "25"))
        if not 1 <= limit <= 100:
            raise ValueError()
        after = _parse_uuid(query["after"]) if query.get("after") else None
    except (ValueError, TypeError):
        raise HttpError(400, "Invalid request values", code="invalid_request") from None
    rows = repository.list_orders(company_id, limit + 1, after)
    has_more = len(rows) > limit
    page = rows[:limit]
    return 200, {
        "items": [
            _safe_order(order, receipt_state=repository.get_receipt_state(company_id, order["id"], order.get("estado")))
            for order in page
        ],
        "next_cursor": page[-1]["id"] if has_more and page else None,
    }


def _sql_error(error):
    return {
        "42501": (403, "forbidden"),
        "P0002": (404, "not_found"),
        "22023": (400, "invalid_request"),
        "22P02": (400, "invalid_request"),
        "23514": (409, "invalid_state"),
        "40001": (409, "stale_version"),
    }.get(getattr(error, "sqlstate", None), (500, "internal_error"))


def lambda_handler(event: dict[str, Any], context: Any):
    from tenant_security.db import db_connection

    correlation = _header(event, "x-correlation-id") or str(uuid4())
    try:
        claims = _claims(event)
        tenant = _parse_uuid(_header(event, "x-tenant-id"))
        with db_connection(tenant_id=tenant, correlation_id=correlation,
                           operation="administration.purchase.read") as connection:
            auth = resolve_auth(event, connection, verified_claims=claims)
            connection.execute("SELECT set_config('app.current_user_id', %s, true)", (str(auth.user_id),))
            status, body = _request(event, InventoryReceiptsRepository(connection))
        return api_response(status, {**body, "correlation_id": correlation})
    except HttpError as error:
        return api_response(error.status, {
            "error": {"code": error.code, "message": error.message},
            "correlation_id": correlation,
        })
    except Exception as error:
        status, code = _sql_error(error)
        return api_response(status, {
            "error": {"code": code, "message": "Purchase orders could not be validated"},
            "correlation_id": correlation,
        })
