from decimal import Decimal
from math import isfinite
from typing import Any
from uuid import UUID, uuid4

from tenant_security.auth import resolve_auth
from tenant_security.http import HttpError, api_response, parse_body

from .repository import ProductsRepository
from .storage import products_repository
from standard_serverless.http import parse_body_exact, standard_response, standard_error
from standard_serverless.store import StorageConflict, StorageNotActive
from .media import ProductMedia
from .information import validate_information


def _header(event: dict[str, Any], name: str) -> str | None:
    return {key.lower(): value for key, value in (event.get("headers") or {}).items()}.get(name.lower())


def _claims(event: dict[str, Any]) -> dict[str, Any]:
    claims = event.get("requestContext", {}).get("authorizer", {}).get("jwt", {}).get("claims")
    if not isinstance(claims, dict) or not claims.get("iss") or not claims.get("sub"):
        raise HttpError(401, "Verified JWT claims are required", code="unauthorized")
    return claims


def _validate_product_attributes(payload: dict[str, Any]) -> None:
    if "price" in payload:
        price = payload["price"]
        if type(price) not in (int, float, Decimal) or not isfinite(price) or price <= 0:
            raise HttpError(400, "Price must be a positive finite number", code="invalid_request")
    attributes = payload.get("attributes")
    if attributes is None:
        return
    if not isinstance(attributes, dict):
        raise HttpError(400, "attributes must be an object", code="invalid_request")
    validate_information(attributes)
    catalog = attributes.get("_catalog")
    if catalog is None:
        return
    if not isinstance(catalog, dict) or not isinstance(catalog.get("attribute_codes", []), list) or not isinstance(catalog.get("variants", []), list):
        raise HttpError(400, "Invalid product variants", code="invalid_request")
    variants = catalog.get("variants", [])
    if len(variants) > 200:
        raise HttpError(400, "A product supports up to 200 variants", code="invalid_request")
    skus: set[str] = set()
    for variant in variants:
        if not isinstance(variant, dict) or not isinstance(variant.get("key"), str) or not isinstance(variant.get("values"), dict):
            raise HttpError(400, "Invalid product variant", code="invalid_request")
        sku = str(variant.get("sku") or "").strip().casefold()
        if sku and sku in skus:
            raise HttpError(400, "Variant SKUs must be unique", code="invalid_request")
        if sku:
            skus.add(sku)


def _request(event: dict[str, Any], repository: ProductsRepository, media: ProductMedia | None = None, body_parser=parse_body) -> tuple[int, Any]:
    http = event.get("requestContext", {}).get("http", {})
    method = http.get("method", event.get("httpMethod", "GET")).upper()
    product_id = (event.get("pathParameters") or {}).get("product_id")
    if product_id:
        UUID(product_id)
    path = http.get("path", event.get("rawPath", ""))
    if method == "POST" and path.endswith("/catalog/categories/images/upload-request"):
        repository.require_category_write()
        if media is None:
            raise HttpError(503, "Category media is not configured", code="media_unavailable")
        try:
            return 201, media.upload_request("categories", body_parser(event))
        except ValueError:
            raise HttpError(400, "Use a JPG, PNG or WebP image up to 5 MB", code="invalid_image")
    if method == "POST" and product_id and path.endswith("/images/upload-request"):
        repository.require_write()
        repository.get(product_id)
        if media is None:
            raise HttpError(503, "Product media is not configured", code="media_unavailable")
        try:
            return 201, media.upload_request(product_id, body_parser(event))
        except ValueError:
            raise HttpError(400, "Use a JPG, PNG or WebP image up to 5 MB", code="invalid_image")
    if method == "GET" and product_id:
        return 200, repository.get(product_id)
    if method == "GET":
        query = event.get("queryStringParameters") or {}
        limit = int(query.get("limit", 50))
        offset = int(query.get("offset", 0))
        if not 1 <= limit <= 100 or offset < 0:
            raise HttpError(400, "Invalid pagination", code="invalid_request")
        return 200, repository.list(query.get("status"), query.get("search"), limit, offset)
    if method == "POST" and not product_id:
        payload = body_parser(event)
        _validate_product_attributes(payload)
        key = _header(event, "idempotency-key")
        if not {"name", "price"} <= payload.keys() or not key or not 1 <= len(key) <= 128:
            raise HttpError(400, "name, price and Idempotency-Key are required", code="invalid_request")
        return 201, repository.create(payload, key)
    if method == "PATCH" and product_id:
        payload = body_parser(event)
        _validate_product_attributes(payload)
        if "version" not in payload or len(payload) < 2:
            raise HttpError(400, "version and at least one change are required", code="invalid_request")
        return 200, repository.update(product_id, payload)
    raise HttpError(404, "Route not found", code="not_found")


def _sql_error(error: Exception) -> HttpError:
    mapping = {"22023": (400, "invalid_request"), "23514": (409, "invalid_product"),
               "23505": (409, "idempotency_conflict"), "40001": (409, "stale_version"),
               "42501": (403, "forbidden"), "P0002": (404, "not_found")}
    status, code = mapping.get(getattr(error, "sqlstate", None), (500, "internal_error"))
    return HttpError(status, "Product request could not be completed", code=code)


def lambda_handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    from standard_serverless.probe import storage_probe
    probe = storage_probe(event, context)
    if probe is not None:
        return probe
    from tenant_security.db import db_connection

    correlation_id = _header(event, "x-correlation-id") or str(uuid4())
    try:
        claims = _claims(event)
        tenant_id = _header(event, "x-tenant-id")
        if not tenant_id:
            raise HttpError(400, "X-Tenant-Id is required", code="invalid_request")
        UUID(tenant_id)
        method = event.get("requestContext", {}).get("http", {}).get("method", "GET").upper()
        product_id = (event.get("pathParameters") or {}).get("product_id")
        operation = "catalog.products.read" if method == "GET" else "catalog.products.update" if product_id else "catalog.products.create"
        path = event.get("requestContext", {}).get("http", {}).get("path", event.get("rawPath", ""))
        category_upload = method == "POST" and path.endswith("/catalog/categories/images/upload-request")
        if category_upload:
            operation = "catalog.categories.update"
        with db_connection(tenant_id=tenant_id, correlation_id=correlation_id, operation=operation) as connection:
            auth = resolve_auth(event, connection, verified_claims=claims)
            connection.execute("SELECT set_config('app.current_user_id',%s,true)", (str(auth.user_id),))
            repository, standard = products_repository(connection, str(UUID(tenant_id)), auth.user_id, correlation_id)
            status, body = _request(event, repository, ProductMedia(tenant_id) if method == "POST" and (product_id or category_upload) else None,
                                    parse_body_exact if standard else parse_body)
        return standard_response(status, body) if standard else api_response(status, body)
    except (PermissionError, StorageConflict, StorageNotActive) as error:
        return standard_error(error, correlation_id)
    except HttpError as error:
        return api_response(error.status, {"error": {"code": error.code, "message": error.message}, "correlation_id": correlation_id})
    except (ValueError, TypeError):
        return api_response(400, {"error": {"code": "invalid_request", "message": "Invalid request values"}, "correlation_id": correlation_id})
    except Exception as error:
        mapped = _sql_error(error)
        return api_response(mapped.status, {"error": {"code": mapped.code, "message": mapped.message}, "correlation_id": correlation_id})
