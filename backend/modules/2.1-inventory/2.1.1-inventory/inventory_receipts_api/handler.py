import re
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


# Unified purchase-order status (database 135): one feminine vocabulary shared with Finanzas.
STATUSES = ("borrador", "enviada", "recibida", "aprobada", "transito", "recepcion", "completada")
RECEIPT_STATUSES = frozenset(STATUSES) - {"borrador"}
_ALIASES = {
    "draft": "borrador",
    "aprobado": "aprobada", "approved": "aprobada",
    "enviado": "enviada", "sent": "enviada", "issued": "enviada",
    "en_transito": "transito", "in_transit": "transito",
    "en_recepcion": "recepcion", "receiving": "recepcion", "partial_receipt": "recepcion",
    "recibido": "recibida", "received": "recibida",
    "completado": "completada", "completed": "completada",
}


def normalize_status(value):
    """Map any known spelling (masculine, English, accented) to the unified feminine status, or None."""
    if not isinstance(value, str):
        return None
    key = value.strip().lower().replace("á", "a").replace("ó", "o").replace(" ", "_")
    key = _ALIASES.get(key, key)
    return key if key in STATUSES else None


def _validation(order, *, detail=False):
    reasons = []
    if order.get("clase") != "orden_compra":
        reasons.append({"code": "not_purchase_order", "message": "El documento no es una orden de compra."})
    status = normalize_status(order.get("estado"))
    if status == "borrador":
        reasons.append({"code": "draft_not_issued", "message": "La orden sigue en borrador y todavía no ha sido enviada por Compras."})
    elif status not in RECEIPT_STATUSES:
        reasons.append({"code": "receipt_state_undefined", "message": "El estado de la orden no está habilitado para recepción."})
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


def _safe_order(order, *, detail=False):
    status = normalize_status(order.get("estado")) or order.get("estado")
    version = order.get("estado_version") or 0
    blind_count = status in {"transito", "recepcion"}
    result = {
        "id": order.get("id"),
        "company_id": order.get("company_id"),
        "number": order.get("numero"),
        "date": order.get("fecha"),
        "supplier_id": order.get("proveedor_id"),
        "supplier": order.get("proveedor"),
        "status": status,
        "receipt_status": status,
        "purchase_status": status,
        "status_version": version,
        "receipt_version": version,
        "origin": order.get("origen"),
        "node_id": order.get("nodo_id"),
        "node": order.get("nodo"),
        "currency": order.get("moneda"),
        "base_currency": order.get("moneda_base"),
        "total": None if blind_count else order.get("total"),
        "total_base": None if blind_count else order.get("total_base"),
        "receipt_validation": _validation(order, detail=detail),
    }
    if detail:
        result["blind_count_required"] = blind_count
        result["lines"] = []
        for line in order.get("lineas", []):
            safe_line = {
                "line_id": line.get("id"),
                "product_id": line.get("product_id") or line.get("producto_id"),
                "sku": line.get("sku") or line.get("codigo"),
                "description": line.get("descripcion"),
            }
            if not blind_count:
                safe_line["quantity_ordered"] = line.get("cantidad")
            result["lines"].append(safe_line)
    return result


def _request(event, repository):
    http = event.get("requestContext", {}).get("http", {})
    method = http.get("method", event.get("httpMethod", "GET")).upper()
    params = event.get("pathParameters") or {}
    company_id = _parse_uuid(params.get("company_id"))
    order_id = params.get("purchase_order_id")
    query = event.get("queryStringParameters") or {}
    path = event.get("rawPath") or event.get("path") or ""
    if order_id and path.rstrip("/").endswith("/count"):
        order_id = _parse_uuid(order_id)
        if method == "POST":
            if query:
                raise HttpError(400, "Invalid request values", code="invalid_request")
            body = parse_body(event)
            invoice_number = body.get("invoice_number")
            if set(body) != {"invoice_number"} or not isinstance(invoice_number, str) or not 1 <= len(invoice_number.strip()) <= 120:
                raise HttpError(400, "Invalid receipt invoice number", code="invalid_request")
            return 201, {"item": repository.start_count(company_id, order_id, invoice_number.strip())}
        if method == "GET":
            if query:
                raise HttpError(400, "Invalid request values", code="invalid_request")
            return 200, {"item": repository.get_count(company_id, order_id)}
        if method == "PUT":
            if query:
                raise HttpError(400, "Invalid request values", code="invalid_request")
            body = parse_body(event)
            lines = body.get("lines")
            version = body.get("version")
            if set(body) != {"lines", "version"} or type(version) is not int or version < 1 or not isinstance(lines, list) or not 1 <= len(lines) <= 500:
                raise HttpError(400, "Invalid receipt count", code="invalid_request")
            normalized_lines = []
            for line in lines:
                if not isinstance(line, dict) or set(line) != {"line_id", "quantity"}:
                    raise HttpError(400, "Invalid receipt count line", code="invalid_request")
                line_id = _parse_uuid(line.get("line_id"))
                quantity = line.get("quantity")
                if not isinstance(quantity, (str, int, float)) or isinstance(quantity, bool) or not re.fullmatch(r"(?:0|[1-9][0-9]{0,11})(?:\.[0-9]{1,6})?", str(quantity)):
                    raise HttpError(400, "Invalid receipt count quantity", code="invalid_request")
                normalized_lines.append({"line_id": line_id, "quantity": str(quantity)})
            return 200, {"item": repository.save_count(company_id, order_id, version, normalized_lines)}
        raise HttpError(404, "Route not found", code="not_found")
    if method == "PATCH" and order_id:
        if query:
            raise HttpError(400, "Invalid request values", code="invalid_request")
        body = parse_body(event)
        status = normalize_status(body.get("status"))
        if set(body) != {"status", "version"} or status is None:
            raise HttpError(400, "Invalid receipt status", code="invalid_request")
        version = body.get("version")
        if type(version) is not int or not 0 <= version < 9223372036854775807:
            raise HttpError(400, "Invalid receipt version", code="invalid_request")
        order_id = _parse_uuid(order_id)
        order = repository.get_order(company_id, order_id)
        if not order or order.get("clase") != "orden_compra":
            raise HttpError(404, "Purchase order not found", code="not_found")
        # Any transition is allowed (including completada); the database checks permission and version.
        result = repository.change_status(company_id, order_id, status, version)
        return 200, {"item": _safe_order(result or order, detail=True)}
    if method != "GET":
        raise HttpError(404, "Route not found", code="not_found")
    if order_id:
        if query:
            raise HttpError(400, "Invalid request values", code="invalid_request")
        order = repository.get_order(company_id, _parse_uuid(order_id))
        if not order:
            raise HttpError(404, "Purchase order not found", code="not_found")
        return 200, {"item": _safe_order(order, detail=True)}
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
        "items": [_safe_order(order) for order in page],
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
