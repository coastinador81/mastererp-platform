"""Public product facts stored in the existing versioned attributes document."""
import re
from urllib.parse import urlsplit
from tenant_security.http import HttpError

TEXT_FIELDS = {"details", "logistics", "ingredients", "allergens", "nutrition"}
FIELDS = TEXT_FIELDS | {"itf", "technical_sheet_url"}


def validate_information(attributes):
    if "product_information" not in attributes:
        return
    info = attributes["product_information"]
    if not isinstance(info, dict) or set(info) - FIELDS:
        raise HttpError(400, "Invalid product information fields", code="invalid_request")
    for key, value in info.items():
        maximum = 4000 if key in TEXT_FIELDS else 2048 if key == "technical_sheet_url" else 14
        if not isinstance(value, str) or not value.strip() or len(value) > maximum:
            raise HttpError(400, "Invalid product information value", code="invalid_request")
        if key == "itf" and not re.fullmatch(r"[0-9]{14}", value):
            raise HttpError(400, "Box ITF must contain 14 digits", code="invalid_request")
        if key == "technical_sheet_url":
            try:
                url = urlsplit(value)
                valid = (url.scheme == "https" and url.hostname and not url.username
                         and not url.password and not any(char.isspace() or ord(char) < 32 for char in value)
                         and "\\" not in value)
                _ = url.port
            except ValueError:
                valid = False
            if not valid:
                raise HttpError(400, "Technical sheet requires a public HTTPS URL", code="invalid_request")
