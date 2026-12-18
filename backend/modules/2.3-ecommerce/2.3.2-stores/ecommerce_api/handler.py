import hashlib
import json
import os
import re
import secrets
from decimal import Decimal, InvalidOperation
from datetime import date, datetime, timedelta, timezone
from typing import Any
from uuid import UUID, uuid4

from tenant_security.auth import resolve_auth
from tenant_security.http import HttpError, api_response, parse_body

from standard_serverless.http import parse_body_exact, standard_response, standard_error
from standard_serverless.store import StorageConflict, StorageNotActive
from standard_serverless.collation import configured_sort_key
from standard_serverless.control_plane import operational_context
from .dynamo_store_directory import StoreDirectory
from .public_storage import public_repository
from . import dynamo_invitations
from standard_serverless.routing import registry_from_environment
from .storefront_repository import StorefrontRepository
from .repository import EcommerceRepository
from .dynamo_fiscal_profile import validate_company_profile as _validate_company_profile
from .media import StoreMedia
from .phone import normalize_phone, profile_country
from .discovery import validate_discovery_configuration as _validate_discovery_configuration
from .localization import validate_localization
from .bank_transfer import validate_bank_transfer
from .manual_payments import validate_custom_methods as _validate_custom_methods, declaration_fields


def _database_failure(error):
    sqlstate = getattr(error, "sqlstate", None)
    constraint = getattr(getattr(error, "diag", None), "constraint_name", None)
    status, code = ((409, "duplicate_payment_reference")
                    if sqlstate == "23505" and constraint == "referencias_pago_reportadas_pkey"
                    else {"22023": (400, "invalid_request"), "23505": (409, "conflict"), "23514": (409, "delivery_method_unavailable"), "40001": (409, "stale_version"), "42501": (403, "forbidden"), "55000": (409, "store_not_empty"), "P0002": (404, "not_found")}.get(sqlstate, (500, "internal_error")))
    detail = ("Esta referencia de pago ya fue utilizada en otro pedido."
              if code == "duplicate_payment_reference"
              else str(error).split("\n", 1)[0] if status != 500 else "E-commerce request failed")
    return status, code, detail


def _validate_payment_configuration(changes):
    if not isinstance(changes, dict) or "configuration" not in changes:
        return
    configuration = changes["configuration"]
    if not isinstance(configuration, dict):
        raise HttpError(400, "Invalid store configuration", code="invalid_request")
    validate_localization(configuration)
    support = configuration.get("customerSupport", {})
    if not isinstance(support, dict):
        raise HttpError(400, "Invalid customer support configuration", code="invalid_store_contact")
    whatsapp = support.get("whatsapp")
    if whatsapp is not None:
        if not isinstance(whatsapp, str) or not whatsapp.startswith('+'):
            raise HttpError(400, "Support WhatsApp requires an international telephone number", code="invalid_store_contact")
        try:
            support['whatsapp'], _ = normalize_phone(whatsapp)
        except HttpError:
            raise HttpError(400, "Support WhatsApp requires a valid international telephone number", code="invalid_store_contact") from None
    _validate_discovery_configuration(configuration.get("discovery"))
    if configuration.get("storefrontLayout", "standard") not in ("standard", "salas-correia"):
        raise HttpError(400, "Invalid Storefront layout", code="invalid_request")
    payments = configuration.get("payments", {})
    details = configuration.get("paymentDetails", {})
    if not isinstance(payments, dict) or not isinstance(details, dict):
        raise HttpError(400, "Invalid payment configuration", code="invalid_request")
    for key in ("efectivo", "al-recibir", "pago-movil", "transferencia", "punto-venta-entrega", "punto-venta-retiro"):
        if key in payments and not isinstance(payments[key], bool):
            raise HttpError(400, "Payment flags must be boolean", code="invalid_request")
    providers = configuration.get("paymentProviders", {})
    if not isinstance(providers, dict) or set(providers) - {"stripe", "paypal"}:
        raise HttpError(400, "Invalid payment provider configuration", code="invalid_request")
    for code, item in providers.items():
        methods = item.get("methods") if isinstance(item, dict) else None
        if (not isinstance(item, dict) or set(item) != {"enabled", "methods"} or not isinstance(item["enabled"], bool)
                or not isinstance(methods, dict) or len(methods) > 32
                or any(not isinstance(method_code, str)
                       or not re.fullmatch(r"[a-z0-9_]{1,40}", method_code)
                       for method_code in methods)
                or any(not isinstance(enabled, bool) for enabled in methods.values())
                or item["enabled"] and not any(methods.values())):
            raise HttpError(400, "Invalid payment provider methods", code="invalid_request")
    _validate_custom_methods(details.get("customMethods", []))
    mobile = details.get("mobilePayment")
    transfer = details.get("bankTransfer")
    if isinstance(mobile, dict) and "name" in mobile and (not isinstance(mobile["name"], str) or not 2 <= len(mobile["name"].strip()) <= 60):
        raise HttpError(400, "Invalid manual payment name", code="invalid_request")
    if "exchangeRate" in configuration and _declared_exchange_rate(configuration["exchangeRate"]) is None:
        raise HttpError(400, "Invalid published exchange rate", code="invalid_request")
    if payments.get("pago-movil") is True and (not isinstance(mobile, dict)
            or not re.fullmatch(r"[VEJG]-?\d{6,12}", str(mobile.get("document", "")), re.I)
            or not re.fullmatch(r"0\d{10}", str(mobile.get("phone", "")))
            or not re.fullmatch(r"\d{4}", str(mobile.get("bankCode", "")))):
        raise HttpError(400, "Invalid mobile payment recipient", code="invalid_request")
    if payments.get("transferencia") is True and isinstance(transfer, dict) and transfer.get("schemaVersion") == 2:
        validate_bank_transfer(transfer)
    elif payments.get("transferencia") is True and (not isinstance(transfer, dict)
            or not re.fullmatch(r"[VEJG]-?\d{6,12}", str(transfer.get("document", "")), re.I)
            or not re.fullmatch(r"\d{4}", str(transfer.get("bankCode", "")))
            or not re.fullmatch(r"\d{10,30}", str(transfer.get("accountNumber", "")))):
        raise HttpError(400, "Invalid bank transfer recipient", code="invalid_request")


def _validate_store_branding(changes):
    if not isinstance(changes, dict) or "branding" not in changes:
        return
    branding = changes["branding"]
    allowed = {"primaryColor", "secondaryColor", "logoUrl", "faviconUrl"}
    if not isinstance(branding, dict) or set(branding) - allowed:
        raise HttpError(400, "Invalid store branding", code="invalid_request")
    for key in ("primaryColor", "secondaryColor"):
        value = branding.get(key)
        if not isinstance(value, str) or not re.fullmatch(r"#[0-9A-Fa-f]{6}", value):
            raise HttpError(400, "Invalid store color", code="invalid_request")
    for key in ("logoUrl", "faviconUrl"):
        url = branding.get(key, "")
        if not isinstance(url, str) or len(url) > 1000 or (url and not re.fullmatch(r"https://[^\s]+", url)):
            raise HttpError(400, "Invalid store image URL", code="invalid_request")



def _validate_customer_profile(payload):
    if not isinstance(payload, dict) or not all(isinstance(payload.get(field), str) for field in ("name", "phone", "birthDate")):
        raise HttpError(400, "Profile fields are required", code="invalid_request")
    photo_url = payload.get("photoUrl")
    if photo_url is not None and not isinstance(photo_url, str):
        raise HttpError(400, "La foto del perfil no es válida.", code="invalid_profile_photo")
    name, birth_date = payload["name"].strip(), payload["birthDate"].strip()
    photo_url = photo_url.strip() if photo_url else None
    if not 1 <= len(name) <= 200:
        raise HttpError(400, "El nombre es obligatorio.", code="invalid_profile_name")
    phone, country = normalize_phone(payload['phone'], payload.get('phoneCountry'))
    if birth_date:
        try:
            parsed = date.fromisoformat(birth_date)
        except ValueError:
            raise HttpError(400, "Selecciona una fecha de nacimiento válida.", code="invalid_profile_birth_date") from None
        today = datetime.now(timezone.utc).date()
        oldest_minor = today.replace(year=today.year - 13)
        if parsed > oldest_minor:
            raise HttpError(400, "Debes tener al menos 13 años para usar la tienda.", code="invalid_profile_birth_date")
    if photo_url and not re.fullmatch(r"https://[^\s]+", photo_url):
        raise HttpError(400, "La foto del perfil no es válida.", code="invalid_profile_photo")
    return {**payload, "name": name, "phone": phone, "phoneCountry": country, "birthDate": birth_date or None, "photoUrl": photo_url}


def _header(event, name):
    return {k.lower(): v for k, v in (event.get("headers") or {}).items()}.get(name.lower())


def _claims(event):
    claims = event.get("requestContext", {}).get("authorizer", {}).get("jwt", {}).get("claims")
    if not isinstance(claims, dict) or not claims.get("iss") or not claims.get("sub"):
        raise HttpError(401, "Verified JWT claims are required", code="unauthorized")
    return claims


def _verified_profile(claims):
    verified = claims.get("email_verified")
    if (claims.get("iss") != os.environ.get("COGNITO_ISSUER")
            or claims.get("aud") != os.environ.get("STOREFRONT_COGNITO_CLIENT_ID")
            or claims.get("token_use") != "id" or verified not in (True, "true")
            or not claims.get("email") or len(claims["email"]) > 254):
        raise HttpError(401, "Verified customer profile is required", code="unauthorized") from None
    return claims


def _request(event, repository, public=False, media=None, body_parser=parse_body):
    request = event.get("requestContext", {}).get("http", {})
    method = request.get("method", "GET").upper()
    path = request.get("path", "")
    params = event.get("pathParameters") or {}
    company_id, store_id = params.get("company_id"), params.get("store_id")
    if public:
        query = event.get("queryStringParameters") or {}
        domain = query.get("domain") or (_header(event, "host") or "").split(":")[0]
        if not domain:
            raise HttpError(400, "Store domain is required", code="invalid_request")
        node_id = query.get("node_id")
        if node_id:
            UUID(node_id)
        limit = int(query.get("limit", 100))
        if "offset" in query:
            return 200, repository.public_catalog(domain, limit, node_id, int(query["offset"]))
        return 200, repository.public_catalog(domain, limit, node_id)
    UUID(company_id or "")
    if path.endswith("/stores/selection"):
        if method == "GET":
            return 200, {"store_id": repository.selected_store(company_id)}
        if method == "PUT":
            payload = body_parser(event)
            try:
                store_id = str(UUID(str(payload.get("store_id", ""))))
            except ValueError:
                raise HttpError(400, "Valid store is required", code="invalid_request") from None
            return 200, {"store_id": str(repository.select_store(company_id, store_id))}
        raise HttpError(404, "Route not found", code="not_found")
    if method == "GET" and path.endswith("/payment-providers"):
        return 200, {"schema_version": "commerce-provider-publication-v1",
                     "items": repository.payment_providers(company_id)}
    if store_id:
        UUID(store_id)
    if path.endswith("/domains") and store_id:
        if method == "GET":
            return 200, {"items": repository.domains(company_id, store_id)}
        if method == "PUT":
            payload = body_parser(event)
            domain, domain_type, version = (payload.get("domain"), payload.get("type"),
                                             payload.get("version"))
            if (not isinstance(domain, str) or not 4 <= len(domain) <= 253
                    or domain != domain.lower() or not re.fullmatch(r"[a-z0-9.-]+", domain)
                    or domain_type not in ("MANAGED_SUBDOMAIN", "CUSTOM")
                    or not isinstance(version, int) or version < 1):
                raise HttpError(400, "Invalid store domain request", code="invalid_request")
            return 200, repository.request_domain(
                company_id, store_id, domain, domain_type, version)
        raise HttpError(404, "Route not found", code="not_found")
    if method == "GET" and store_id:
        return 200, repository.get(company_id, store_id)
    if method == "GET":
        query = event.get("queryStringParameters") or {}
        return 200, {"items": repository.list(company_id, int(query.get("limit", 50)))}
    payload = body_parser(event)
    if method == "POST" and store_id and path.endswith("/logo/upload-request"):
        repository.get(company_id, store_id)
        try:
            return 201, media.logo_upload_request(company_id, store_id, payload)
        except (KeyError, ValueError):
            raise HttpError(400, "Logo must be JPG, PNG or WEBP and no larger than 2 MB", code="invalid_logo") from None
    customer_id = params.get("customer_id")
    if method == "POST" and store_id and customer_id:
        UUID(customer_id)
        ttl_hours = payload.get("ttl_hours", 24)
        if not isinstance(ttl_hours, int) or not 1 <= ttl_hours <= 168:
            raise HttpError(400, "ttl_hours must be between 1 and 168", code="invalid_request")
        token = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(token.encode()).hexdigest()
        result = repository.create_invitation(company_id, store_id, customer_id, token_hash,
                                              datetime.now(timezone.utc) + timedelta(hours=ttl_hours))
        return 201, {**result, "token": token}
    if method == "POST" and not store_id:
        if not {"node_id", "domain", "name"} <= payload.keys():
            raise HttpError(400, "node_id, domain and name are required", code="invalid_request")
        _validate_payment_configuration(payload.get("changes", {}))
        return 201, repository.configure(company_id, None, payload)
    if method == "PATCH" and store_id:
        if "version" not in payload or "changes" not in payload:
            raise HttpError(400, "version and changes are required", code="invalid_request")
        _validate_payment_configuration(payload["changes"])
        _validate_store_branding(payload["changes"])
        _validate_company_profile(payload.get("company_profile"))
        return 200, repository.configure(company_id, store_id, payload)
    if method == "DELETE" and store_id:
        if (not isinstance(payload.get("version"), int) or payload["version"] < 1
                or not isinstance(payload.get("confirmation"), str)
                or not payload["confirmation"]):
            raise HttpError(400, "Version and store name confirmation are required",
                            code="invalid_request")
        return 200, repository.delete_draft(
            company_id, store_id, payload["version"], payload["confirmation"])
    raise HttpError(404, "Route not found", code="not_found")


def _claim(event, repository, claims):
    payload = parse_body(event)
    token = payload.get("invitation_token")
    if not isinstance(token, str) or len(token) < 32:
        raise HttpError(400, "Invitation token is required", code="invalid_request")
    return 200, repository.claim_identity(_verified_profile(claims), token)


def _register(event, repository, claims):
    payload = parse_body(event)
    domain = payload.get("domain")
    if not isinstance(domain, str) or not domain:
        raise HttpError(400, "Store domain is required", code="invalid_request")
    return 200, repository.register_identity(_verified_profile(claims), domain)


def _public_delivery_quote(repository, domain, node_id, method_id, subtotal, delivery):
    quote = repository.delivery_quote(domain, node_id, method_id, subtotal, delivery)
    if quote["method_type"] == "PICKUP":
        return {**quote, "rule": {"kind": "FREE", "currency": quote["currency"]}}
    if quote["rule"].get("kind") in ("DISTANCE", "MIXED") and quote.get("distance_km") is None:
        raise HttpError(400, "Geocoded delivery locations are required", code="invalid_delivery_address")
    return quote


def _checkout(event, repository, claims, payload=None):
    if payload is None:
        payload = parse_body(event)
    key = _header(event, "idempotency-key")
    required = {"domain", "items", "delivery", "delivery_method", "payment_method"}
    if (not required <= payload.keys() or not isinstance(key, str)
            or not 1 <= len(key) <= 128 or not isinstance(payload["items"], list)
            or not payload["items"] or not isinstance(payload["delivery"], dict)):
        raise HttpError(400, "Checkout fields and Idempotency-Key are required", code="invalid_request")
    delivery = payload["delivery"]
    try:
        UUID(str(payload.get("node_id", "")))
    except ValueError:
        raise HttpError(400, "Valid store node is required", code="invalid_request") from None
    delivery_method = payload.get("delivery_method_id")
    try:
        UUID(str(delivery_method or ""))
    except ValueError:
        raise HttpError(400, "Valid delivery method is required", code="invalid_delivery_method") from None
    if payload.get("delivery_method") != "pickup":
        latitude, longitude = delivery.get("latitude"), delivery.get("longitude")
        if (not isinstance(delivery.get("address"), str) or not 5 <= len(delivery["address"].strip()) <= 500
                or isinstance(latitude, bool) or not isinstance(latitude, (int, float, Decimal)) or not -90 <= latitude <= 90
                or isinstance(longitude, bool) or not isinstance(longitude, (int, float, Decimal)) or not -180 <= longitude <= 180):
            raise HttpError(400, "A geocoded delivery address is required", code="invalid_delivery_address")
    method = payload.get("payment_method")
    reference = payload.get("payment_reference")
    generic_transfer = method == "transfer" and (repository.payment_configuration(payload["domain"], payload["node_id"]).get("paymentDetails", {}).get("bankTransfer") or {}).get("schemaVersion") == 2
    payload["_generic_transfer"] = bool(generic_transfer)
    if generic_transfer:
        if reference is not None and (not isinstance(reference,str) or len(reference)>80):
            raise HttpError(400,"Invalid bank transfer reference",code="invalid_request")
    valid_reference = isinstance(reference, str) and bool(re.fullmatch(
        r"[A-Za-z0-9][A-Za-z0-9 ._/-]{3,39}" if method == "custom" else r"[0-9]{4,40}", reference))
    if method not in ("cash", "pos", "mobile", "transfer", "custom", "stripe", "paypal") or (method not in ("cash", "pos", "stripe", "paypal") and not valid_reference and not generic_transfer):
        raise HttpError(400, "Valid payment method and reference are required", code="invalid_request")
    if method == "custom" and not re.fullmatch(r"[a-z0-9-]{1,40}", str(payload.get("payment_method_id", ""))):
        raise HttpError(400, "Valid payment method is required", code="invalid_request")
    if method == "custom":
        payload["payment_fields"] = declaration_fields(payload.get("payment_fields", {}))
    payer = None if generic_transfer else _payer(method, payload.get("payer"))
    profile = _verified_profile(claims)
    # The checkout Lambda runs in a private network. Never block an already
    # reported payment while attempting an outbound BCV request here.
    rate = _declared_exchange_rate(repository.published_exchange_rate(payload["domain"], payload["node_id"])) if method in ("mobile", "transfer") and not generic_transfer else None
    if method in ("mobile", "transfer") and not generic_transfer and rate is None:
        raise HttpError(409, "Published exchange rate is unavailable", code="exchange_rate_unavailable")
    order = repository.checkout(profile, {**payload, "_payer": payer, "_exchange_rate": rate}, key)
    if payer:
        repository.save_payment_method(profile, payload["domain"], method, payer)
    return 201, order


def _declared_exchange_rate(value):
    """Accept recent BCV evidence already shown to the customer; Finance still reviews the payment."""
    if not isinstance(value, dict) or value.get("source") != "bcv.today":
        return None
    try:
        rate = Decimal(str(value.get("rate")))
        effective = datetime.fromisoformat(str(value.get("effectiveDate"))).date()
    except (InvalidOperation, ValueError, TypeError):
        return None
    today = datetime.now(timezone.utc).date()
    if rate <= 0 or rate >= Decimal("1000000000000") or not today - timedelta(days=7) <= effective <= today + timedelta(days=1):
        return None
    return {"rate": str(rate), "source": "bcv.today", "effectiveDate": effective.isoformat()}


def _payer(method, payer):
    if payer is None or method not in ("mobile", "transfer"):
        return None
    phone = payer.get("phone") if isinstance(payer, dict) else None
    holder = payer.get("holder") if isinstance(payer, dict) else None
    if (not isinstance(payer, dict)
            or not re.fullmatch(r"\d{4}", str(payer.get("bankCode", "")))
            or not re.fullmatch(r"[VEJGP]-?\d{5,12}", str(payer.get("document", "")), re.I)
            or (phone is not None and not re.fullmatch(r"0\d{10}", str(phone)))
            or (method == "mobile" and phone is None)
            or (holder is not None and (not isinstance(holder, str) or not 2 <= len(holder.strip()) <= 120))):
        raise HttpError(400, "Valid payer details are required", code="invalid_request")
    return {"bankCode": payer["bankCode"], "document": payer["document"], "phone": phone, "holder": holder}


def _customer_portal(event, repository, claims, path, body_parser=parse_body):
    method = event.get("requestContext", {}).get("http", {}).get("method", "GET").upper()
    query = event.get("queryStringParameters") or {}
    domain = query.get("domain")
    if not isinstance(domain, str) or not domain:
        raise HttpError(400, "Store domain is required", code="invalid_request")
    profile = _verified_profile(claims)
    if path == "/v1/storefront/me":
        if method == "GET":
            result = repository.customer_read(profile, domain, "profile")
            result = {**result, 'phoneCountry': profile_country(result)}
            if query.get('phone_countries') == '1':
                result['phoneCountries'] = repository.phone_countries()
            return 200, result
        if method != "PATCH":
            raise HttpError(404, "Route not found", code="not_found")
        return 200, repository.update_profile(profile, domain, _validate_customer_profile(body_parser(event)))
    if path == "/v1/storefront/me/addresses":
        if method == "GET":
            return 200, {"items": repository.customer_read(profile, domain, "addresses")}
        if method != "POST":
            raise HttpError(404, "Route not found", code="not_found")
        payload = body_parser(event)
        required = ("label", "address", "zone", "latitude", "longitude")
        if any(payload.get(field) in (None, "") for field in required):
            raise HttpError(400, "Address fields are required", code="invalid_request")
        return 201, repository.save_address(profile, domain, payload)
    if path.startswith("/v1/storefront/me/addresses/") and method == "PATCH":
        address_id = UUID((event.get("pathParameters") or {}).get("address_id") or "")
        payload = body_parser(event)
        if not isinstance(payload.get("version"), int):
            raise HttpError(400, "Address version is required", code="invalid_request")
        return 200, repository.save_address(profile, domain, payload, address_id)
    if path == "/v1/storefront/me/payment-methods" and method == "GET":
        return 200, {"items": repository.payment_methods(profile, domain)}
    if path == "/v1/storefront/orders" and method == "GET":
        return 200, {"items": repository.customer_read(profile, domain, "orders", limit=int(query.get("limit", 25)))}
    if re.fullmatch(r"/v1/storefront/orders/[0-9a-fA-F-]{36}", path) and method == "PATCH":
        order_id = UUID(path.rsplit("/", 1)[1])
        payload = body_parser(event)
        version, reference, bank = payload.get("version"), payload.get("reference"), payload.get("bank", "")
        key = _header(event, "idempotency-key")
        if (set(payload) - {"version", "reference", "bank"} or type(version) is not int or version < 1
                or not isinstance(reference, str) or not 1 <= len(reference.strip()) <= 80
                or not isinstance(bank, str) or len(bank.strip()) > 120
                or re.search(r"[\x00-\x1f\x7f]", reference + bank)
                or not isinstance(key, str) or not 1 <= len(key) <= 100):
            raise HttpError(400, "Valid payment reference, version and idempotency key are required", code="invalid_request")
        return 200, repository.report_customer_payment(profile, domain, order_id, version, reference.strip(), bank.strip(), key)
    if path.startswith("/v1/storefront/orders/") and method == "GET":
        order_id = UUID((event.get("pathParameters") or {}).get("order_id") or "")
        return 200, repository.customer_read(profile, domain, "orders", item_id=order_id, limit=1)
    raise HttpError(404, "Route not found", code="not_found")


def lambda_handler(event: dict[str, Any], context: Any):
    from standard_serverless.probe import storage_probe
    probe = storage_probe(event, context)
    if probe is not None:
        return probe
    from tenant_security.db import db_connection

    correlation_id = _header(event, "x-correlation-id") or str(uuid4())
    if event.get("source") == "mastererp.exchange-rates" and event.get("detail-type") == "ExchangeRateRefresh":
        try:
            rate = _declared_exchange_rate(event.get("detail"))
            if rate is None:
                raise HttpError(400, "Invalid scheduled exchange rate", code="invalid_exchange_rate")
            with db_connection(correlation_id=correlation_id, operation="catalog.exchange_rates.refresh") as connection:
                body = EcommerceRepository(connection).save_exchange_rate(rate)
            return api_response(200, body)
        except HttpError as error:
            return api_response(error.status, {"error": {"code": error.code, "message": error.message}, "correlation_id": correlation_id})
    path = event.get("requestContext", {}).get("http", {}).get("path", "")
    public = path in ("/v1/storefront/catalog", "/v1/storefront/delivery-methods", "/v1/storefront/delivery-quotes")
    claim = path == "/v1/storefront/identity/claim"
    registration = path == "/v1/storefront/identity/register"
    checkout = path == "/v1/storefront/checkout"
    portal = (path == "/v1/storefront/me"
              or path.startswith("/v1/storefront/me/")
              or path.startswith("/v1/storefront/orders"))
    try:
        tenant = _header(event, "x-tenant-id")
        claims = None if public else _claims(event)
        try:
            UUID(tenant or "")
        except ValueError:
            raise HttpError(400, "Valid X-Tenant-Id is required", code="invalid_request") from None
        method = event.get("requestContext", {}).get("http", {}).get("method")
        exchange_rate_read = path == "/v1/exchange-rates/current" and method == "GET"
        if public:
            operation = "digital_sales.ecommerce.public.read"
        elif exchange_rate_read:
            operation = "catalog.exchange_rates.read"
        elif claim:
            operation = "digital_sales.storefront.identity.claim"
        elif registration:
            operation = "digital_sales.storefront.identity.register"
        elif checkout:
            operation = "digital_sales.storefront.checkout"
        elif portal:
            operation = "digital_sales.storefront.customer.read" if method == "GET" else "digital_sales.storefront.customer.write"
        elif path.endswith("/invitations"):
            operation = "digital_sales.storefront.invitation.create"
        else:
            operation = "digital_sales.ecommerce.read" if method == "GET" else "digital_sales.ecommerce.configure"
        with db_connection(tenant_id=tenant, correlation_id=correlation_id, operation=operation) as connection:
            if not public and not claim and not registration:
                auth = resolve_auth(event, connection, verified_claims=claims)
                connection.execute("SELECT set_config('app.current_user_id',%s,true)", (str(auth.user_id),))
            projection = None
            quote_payload = None
            claim_payload = parse_body(event) if claim else {}
            claim_domain = claim_payload.get('domain')
            if claim and not claim_domain and any(isinstance(value, dict) and value.get('tenant_id') == tenant
                                                   for value in registry_from_environment().values()):
                raise HttpError(400, 'Store domain required for invitation', code='invalid_request')
            if public or portal or checkout or registration or (claim and claim_domain):
                if claim:
                    domain = claim_domain
                elif checkout or registration:
                    quote_payload = parse_body_exact(event)
                    domain = quote_payload.get("domain")
                elif path.endswith('/delivery-quotes'):
                    if method != 'POST':
                        raise HttpError(404, 'Route not found', code='not_found')
                    quote_payload = parse_body_exact(event)
                    domain = quote_payload.get('domain')
                else:
                    domain = (event.get('queryStringParameters') or {}).get('domain')
                    if not domain and path.endswith('/catalog'):
                        domain = (_header(event, 'host') or '').split(':')[0]
                projection = public_repository(connection, tenant, domain)
            repository = projection if projection is not None else EcommerceRepository(connection)
            company = (event.get('pathParameters') or {}).get('company_id')
            directory_route = (method == 'POST' and path.endswith('/stores') or method in ('PATCH','DELETE') and re.search(r'/stores/[0-9a-fA-F-]{36}$', path) or
                               path.endswith('/stores/selection') or path.endswith('/invitations') or path.endswith('/domains') or
                               method == 'GET' and path.endswith('/payment-providers') or
                               method == 'GET' and (path.endswith('/stores') or
                               re.search(r'/stores/[0-9a-fA-F-]{36}$', path)))
            if not (public or portal or checkout or registration or claim) and company and directory_route:
                selected = operational_context(connection, auth.user_id, tenant, company, correlation_id)
                if selected is not None:
                    def reserve_domain(company_id, store_id, domain):
                        connection.execute('SELECT plataforma.standard_store_domain_reserve(%s::uuid,%s::uuid,%s)',
                                           (company_id, store_id, domain))
                        connection.commit()
                    projection = StoreDirectory(selected[0], repository.company_profile, configured_sort_key(), reserve_domain,
                                                repository.update_company_profile)
                    repository = projection
            if projection is not None and (registration or claim):
                if claim:
                    invitation = dynamo_invitations.invitation(projection, domain, claim_payload.get('invitation_token'))
                profile = _verified_profile(claims)
                name = profile.get('name') or profile['email']
                actor = connection.execute(
                    "SELECT plataforma.storefront_registration_actor(%s,%s,%s,%s,%s) AS id",
                    (domain, profile['iss'], profile['sub'], profile['email'], name)).fetchone()['id']
                # Commit the canonical actor first so a retry after a DynamoDB error reuses its ID.
                connection.commit()
                repository = StorefrontRepository(projection, actor, correlation_id, connection)
            if projection is not None and (portal or checkout):
                repository = StorefrontRepository(projection, auth.user_id, correlation_id, connection)
            if path == "/v1/storefront/delivery-methods":
                query = event.get("queryStringParameters") or {}
                domain, node_id = query.get("domain"), query.get("node_id")
                try:
                    UUID(node_id or "")
                except ValueError:
                    raise HttpError(400, "Store domain and valid node are required", code="invalid_request") from None
                if not isinstance(domain, str) or not domain:
                    raise HttpError(400, "Store domain and valid node are required", code="invalid_request")
                status, body = 200, {"items": repository.public_delivery_methods(domain, node_id)}
            elif path == "/v1/storefront/delivery-quotes":
                if method != "POST":
                    raise HttpError(404, "Route not found", code="not_found")
                payload = quote_payload if projection is not None else parse_body(event)
                domain, node_id, method_id = payload.get("domain"), payload.get("node_id"), payload.get("method_id")
                delivery, subtotal = payload.get("delivery"), payload.get("subtotal")
                try:
                    UUID(str(node_id or "")); UUID(str(method_id or ""))
                    if isinstance(subtotal, bool):
                        raise ValueError
                    subtotal = Decimal(str(subtotal)) if projection is not None else float(subtotal)
                except (ValueError, TypeError, InvalidOperation):
                    raise HttpError(400, "Valid delivery quote fields are required", code="invalid_request") from None
                if (not isinstance(domain, str) or not domain or not isinstance(delivery, dict)
                        or not Decimal(str(subtotal)).is_finite() or subtotal < 0):
                    raise HttpError(400, "Valid delivery quote fields are required", code="invalid_request")
                status, body = 200, _public_delivery_quote(repository, domain, node_id, method_id, subtotal, delivery)
            elif exchange_rate_read:
                status, body = 200, repository.current_exchange_rate()
                if body is None:
                    raise HttpError(503, "Exchange rate is unavailable", code="exchange_rate_unavailable")
            elif claim:
                status, body = ((200, dynamo_invitations.redeem(repository, str(actor), invitation)) if projection is not None
                                else _claim(event, repository, claims))
            elif registration:
                status, body = _register(event, repository, claims)
            elif checkout:
                status, body = _checkout(event, repository, claims, quote_payload if projection is not None else None)
            elif portal:
                status, body = _customer_portal(event, repository, claims, path, parse_body_exact if projection is not None else parse_body)
            else:
                media = StoreMedia(tenant) if method == "POST" and path.endswith("/logo/upload-request") else None
                status, body = _request(event, repository, public=public, media=media,
                                        body_parser=parse_body_exact if projection is not None else parse_body)
        return standard_response(status, body) if projection is not None else api_response(status, body)
    except (PermissionError, StorageConflict, StorageNotActive) as error:
        return standard_error(error, correlation_id)
    except HttpError as error:
        return api_response(error.status, {"error": {"code": error.code, "message": error.message}, "correlation_id": correlation_id})
    except Exception as error:
        status, code, detail = _database_failure(error)
        if status in (403, 500):
            print(json.dumps({"level": "error", "correlation_id": correlation_id, "path": path,
                              "error_type": type(error).__name__, "sqlstate": getattr(error, "sqlstate", None),
                              "message": getattr(getattr(error, "diag", None), "message_primary", None)}))
        return api_response(status, {"error": {"code": code, "message": detail}, "correlation_id": correlation_id})
