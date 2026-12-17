import logging
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from tenant_security.auth import resolve_auth
from tenant_security.http import HttpError, api_response, parse_body

from .repository import DeliveryMethodsRepository
from .dynamo_repository import DynamoDeliveryMethodsRepository
from standard_serverless.control_plane import operational_context
from standard_serverless.collation import configured_sort_key
from standard_serverless.http import parse_body_exact, standard_response, standard_error
from standard_serverless.store import StorageConflict, StorageNotActive

LOGGER = logging.getLogger(__name__)
LOGGER.setLevel(logging.INFO)

TYPES = {"PICKUP", "OWN_DELIVERY", "EXTERNAL_CARRIER"}
CREATE_FIELDS = {"type", "name", "description", "configuration"}
UPDATE_FIELDS = {"version", "name", "description", "active", "priority", "configuration"}
BIND_FIELDS = {"version", "provider_code", "connection_ref"}
STORE_FIELDS = {"method_id", "node_id", "enabled", "position", "default", "configuration"}
PRICING_KINDS = {"FREE", "FIXED", "PERCENTAGE", "DISTANCE", "MIXED"}
PRICING_FIELDS = {"kind", "currency", "base_fee", "percentage", "minimum_fee", "maximum_fee",
                  "included_km", "per_extra_km", "maximum_km", "free_from"}


def _header(event, name):
    return {key.lower(): value for key, value in (event.get("headers") or {}).items()}.get(name.lower())


def _claims(event):
    claims = event.get("requestContext", {}).get("authorizer", {}).get("jwt", {}).get("claims")
    if not isinstance(claims, dict) or not claims.get("iss") or not claims.get("sub"):
        raise HttpError(401, "Verified JWT claims are required", code="unauthorized")
    return claims


def _configuration(value, expected_currency):
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise HttpError(400, "configuration must be an object", code="invalid_request")
    nodes = value.get("node_ids", [])
    rules = value.get("pricing_rules", [])
    if not isinstance(nodes, list) or not isinstance(rules, list) or len(nodes) > 100 or len(rules) > 100:
        raise HttpError(400, "Invalid delivery method configuration", code="invalid_request")
    for node_id in nodes:
        UUID(str(node_id))
    for rule in rules:
        if not isinstance(rule, dict) or set(rule) - PRICING_FIELDS or rule.get("kind") not in PRICING_KINDS:
            raise HttpError(400, "Invalid delivery pricing rule", code="invalid_request")
        currency = str(rule.get("currency") or expected_currency or "").upper()
        if not expected_currency or currency != expected_currency:
            raise HttpError(400, "Delivery pricing must use the company base currency", code="invalid_request")
        rule["currency"] = currency
        numeric_fields = PRICING_FIELDS - {"kind", "currency"}
        if any(isinstance(rule.get(field), bool) or not isinstance(rule.get(field), (int, float, Decimal))
               or rule[field] < 0 for field in numeric_fields if field in rule):
            raise HttpError(400, "Delivery pricing amounts must be non-negative numbers", code="invalid_request")
        if (rule.get("minimum_fee") is not None and rule.get("maximum_fee") is not None
                and rule["minimum_fee"] > rule["maximum_fee"]):
            raise HttpError(400, "Minimum delivery fee exceeds maximum fee", code="invalid_request")
    return value


def _request(event, repository, body_parser=parse_body):
    http = event.get("requestContext", {}).get("http", {})
    method = http.get("method", event.get("httpMethod", "GET")).upper()
    path = http.get("path", "")
    params = event.get("pathParameters") or {}
    company_id, delivery_method_id, store_id = params.get("company_id"), params.get("delivery_method_id"), params.get("store_id")
    UUID(company_id or "")
    if delivery_method_id:
        UUID(delivery_method_id)
    if store_id:
        UUID(store_id)
    if method == "GET" and store_id:
        return 200, {"items": repository.store_methods(company_id, store_id)}
    if method == "GET" and delivery_method_id:
        return 200, repository.get(company_id, delivery_method_id)
    if method == "GET":
        query = event.get("queryStringParameters") or {}
        limit = int(query.get("limit", 50))
        status = query.get("status")
        if (not 1 <= limit <= 100 or query.get("active") not in (None, "true", "false")
                or status not in (None, "ARCHIVED")):
            raise HttpError(400, "Invalid filters", code="invalid_request")
        active = None if query.get("active") is None else query["active"] == "true"
        return 200, {"items": repository.list(company_id, active, status, limit)}
    payload = body_parser(event)
    if not isinstance(payload, dict):
        raise HttpError(400, "JSON object required", code="invalid_request")
    if method == "POST" and path.endswith("/delivery-methods/quote-preview"):
        if set(payload) != {"rule", "subtotal", "distance_km"} or not isinstance(payload.get("rule"), dict):
            raise HttpError(400, "Valid quote preview is required", code="invalid_request")
        company_currency = repository.company_currency(company_id)
        if not company_currency:
            raise HttpError(404, "Company not found", code="not_found")
        _configuration({"pricing_rules": [payload["rule"]]}, company_currency)
        try:
            number = Decimal if body_parser is parse_body_exact else float
            subtotal, distance = number(payload["subtotal"]), number(payload["distance_km"])
        except (TypeError, ValueError):
            raise HttpError(400, "Valid quote preview is required", code="invalid_request") from None
        if not Decimal(str(subtotal)).is_finite() or not Decimal(str(distance)).is_finite() or subtotal < 0 or distance < 0:
            raise HttpError(400, "Valid quote preview is required", code="invalid_request")
        return 200, repository.preview_quote(payload["rule"], subtotal, distance)
    if method == "PUT" and store_id:
        items = payload.get("items")
        if set(payload) != {"items"} or not isinstance(items, list) or len(items) > 50:
            raise HttpError(400, "items must be an array of at most 50 entries", code="invalid_request")
        for item in items:
            if not isinstance(item, dict) or set(item) - STORE_FIELDS or not {"method_id", "node_id"} <= set(item):
                raise HttpError(400, "Invalid store delivery method", code="invalid_request")
            UUID(str(item["method_id"])); UUID(str(item["node_id"]))
            if "enabled" in item and not isinstance(item["enabled"], bool):
                raise HttpError(400, "enabled must be boolean", code="invalid_request")
            if "default" in item and not isinstance(item["default"], bool):
                raise HttpError(400, "default must be boolean", code="invalid_request")
            if "position" in item and (not isinstance(item["position"], int) or not 0 <= item["position"] <= 10000):
                raise HttpError(400, "position is out of range", code="invalid_request")
            if "configuration" in item and not isinstance(item["configuration"], dict):
                raise HttpError(400, "configuration must be an object", code="invalid_request")
        return 200, {"items": repository.save_store_methods(company_id, store_id, items)}
    if method == "POST" and path.endswith("/delivery-methods"):
        if set(payload) - CREATE_FIELDS or payload.get("type") not in TYPES or not isinstance(payload.get("name"), str):
            raise HttpError(400, "Valid type and name are required", code="invalid_request")
        company_currency = repository.company_currency(company_id)
        if not company_currency:
            raise HttpError(404, "Company not found", code="not_found")
        payload["configuration"] = _configuration(payload.get("configuration"), company_currency)
        key = _header(event, "idempotency-key")
        if not isinstance(key, str) or not 1 <= len(key) <= 128:
            raise HttpError(400, "A valid Idempotency-Key is required", code="invalid_request")
        return 201, repository.create(company_id, payload, key)
    if method == "PATCH" and delivery_method_id:
        if set(payload) - UPDATE_FIELDS or not isinstance(payload.get("version"), int) or len(payload) < 2:
            raise HttpError(400, "version and valid changes are required", code="invalid_request")
        if "configuration" in payload:
            company_currency = repository.company_currency(company_id)
            if not company_currency:
                raise HttpError(404, "Company not found", code="not_found")
            payload["configuration"] = _configuration(payload["configuration"], company_currency)
        return 200, repository.update(company_id, delivery_method_id, payload)
    if method == "POST" and delivery_method_id and path.endswith("/archive"):
        if not isinstance(payload.get("version"), int) or not isinstance(payload.get("reason"), str) or not 3 <= len(payload["reason"].strip()) <= 500:
            raise HttpError(400, "version and archive reason are required", code="invalid_request")
        return 200, repository.archive(company_id, delivery_method_id, payload)
    if method == "POST" and delivery_method_id and path.endswith("/restore"):
        if not isinstance(payload.get("version"), int) or not isinstance(payload.get("reason"), str) or not 3 <= len(payload["reason"].strip()) <= 500:
            raise HttpError(400, "version and restore reason are required", code="invalid_request")
        return 200, repository.restore(company_id, delivery_method_id, payload)
    if method == "POST" and delivery_method_id and path.endswith("/provider-binding"):
        if (set(payload) != BIND_FIELDS or not isinstance(payload.get("version"), int)
                or not isinstance(payload.get("provider_code"), str)
                or not isinstance(payload.get("connection_ref"), str)
                or not 2 <= len(payload["provider_code"]) <= 80
                or not 8 <= len(payload["connection_ref"].strip()) <= 200):
            raise HttpError(400, "Valid provider binding is required", code="invalid_request")
        return 200, repository.bind_provider(company_id, delivery_method_id, payload)
    raise HttpError(404, "Route not found", code="not_found")


def _sql_error(error):
    status, code = {"22023": (400, "invalid_request"), "23503": (409, "invalid_node"),
                    "23505": (409, "conflict"), "23514": (409, "invalid_state"),
                    "40001": (409, "stale_version"), "42501": (403, "forbidden"),
                    "P0002": (404, "not_found")}.get(getattr(error, "sqlstate", None), (500, "internal_error"))
    return HttpError(status, "Delivery method request could not be completed", code=code)


def lambda_handler(event: dict[str, Any], context: Any):
    from standard_serverless.probe import storage_probe
    probe = storage_probe(event, context)
    if probe is not None:
        return probe
    from tenant_security.db import db_connection
    correlation_id = _header(event, "x-correlation-id") or str(uuid4())
    try:
        claims, tenant_id = _claims(event), _header(event, "x-tenant-id")
        UUID(tenant_id or "")
        method = event.get("requestContext", {}).get("http", {}).get("method", "GET").upper()
        path = event.get("requestContext", {}).get("http", {}).get("path", "")
        params = event.get("pathParameters") or {}
        operation = ("transport.delivery_methods.archive" if path.endswith("/archive")
                     else "transport.delivery_methods.restore" if path.endswith("/restore")
                     else "transport.delivery_methods.bind_provider" if path.endswith("/provider-binding")
                     else "transport.delivery_methods.read" if path.endswith("/quote-preview")
                     else "digital_sales.store_delivery_methods.update" if method == "PUT" and params.get("store_id")
                     else "transport.delivery_methods.read" if method == "GET"
                     else "transport.delivery_methods.create" if method == "POST" else "transport.delivery_methods.update")
        with db_connection(tenant_id=tenant_id, correlation_id=correlation_id, operation=operation) as connection:
            auth = resolve_auth(event, connection, verified_claims=claims)
            connection.execute("SELECT set_config('app.current_user_id',%s,true)", (str(auth.user_id),))
            company = params.get('company_id')
            binding = operational_context(connection, auth.user_id, tenant_id, company, correlation_id)
            def currency(identifier):
                row = connection.execute('SELECT base_currency_code FROM organizacion.companies WHERE tenant_id=%s AND id=%s',
                    (tenant_id, identifier)).fetchone()
                return row['base_currency_code'] if row else None
            repository = DeliveryMethodsRepository(connection) if binding is None else DynamoDeliveryMethodsRepository(
                binding[0], configured_sort_key(), currency)
            status, body = _request(event, repository, parse_body if binding is None else parse_body_exact)
        return api_response(status, body) if binding is None else standard_response(status, body)
    except (PermissionError, StorageConflict, StorageNotActive) as error:
        return standard_error(error, correlation_id)
    except HttpError as error:
        return api_response(error.status, {"error": {"code": error.code, "message": error.message}, "correlation_id": correlation_id})
    except (ValueError, TypeError):
        return api_response(400, {"error": {"code": "invalid_request", "message": "Invalid request values"}, "correlation_id": correlation_id})
    except Exception as error:
        LOGGER.exception("delivery_methods_failed correlation_id=%s sqlstate=%s", correlation_id,
                         getattr(error, "sqlstate", None))
        mapped = _sql_error(error)
        return api_response(mapped.status, {"error": {"code": mapped.code, "message": mapped.message}, "correlation_id": correlation_id})
