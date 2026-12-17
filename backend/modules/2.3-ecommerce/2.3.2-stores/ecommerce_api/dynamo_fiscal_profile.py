"""Delegate fiscal fields to Uonify's authoritative, authorized company service."""
import re
from tenant_security.http import HttpError


def change(directory, company, payload, stamp):
    if payload is None:
        return directory.company_profile(company), []
    validate_company_profile(payload)
    directory.context.require('digital_sales.ecommerce','digital_sales.ecommerce.write')
    if not callable(directory.update_company_profile):
        raise HttpError(503,'Company fiscal service unavailable',code='storage_unavailable')
    return directory.update_company_profile(company,payload), []


def validate_company_profile(profile):
    if profile is None:
        return
    allowed = {"legal_name", "trade_name", "tax_identifier", "address", "phone", "email", "logo_url", "primary_color"}
    if not isinstance(profile, dict) or set(profile) != allowed:
        raise HttpError(400, "Invalid company fiscal profile", code="invalid_request")
    limits = {"legal_name": 250, "trade_name": 250, "tax_identifier": 100, "address": 500,
              "phone": 40, "email": 254, "logo_url": 1000, "primary_color": 7}
    if not isinstance(profile["legal_name"], str) or not profile["legal_name"].strip():
        raise HttpError(400, "Company legal name is required", code="invalid_request")
    if any(not isinstance(value, str) or len(value.strip()) > limits[key] for key, value in profile.items()):
        raise HttpError(400, "Invalid company fiscal profile", code="invalid_request")
    if profile["email"].strip() and not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", profile["email"].strip()):
        raise HttpError(400, "Invalid company email", code="invalid_request")
    if profile["logo_url"].strip() and not re.fullmatch(r"https://[^\s]+", profile["logo_url"].strip()):
        raise HttpError(400, "Invalid company logo URL", code="invalid_request")
    if profile["primary_color"].strip() and not re.fullmatch(r"#[0-9A-Fa-f]{6}", profile["primary_color"].strip()):
        raise HttpError(400, "Invalid company color", code="invalid_request")

