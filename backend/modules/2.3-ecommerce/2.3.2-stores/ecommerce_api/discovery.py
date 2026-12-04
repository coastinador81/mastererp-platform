import re

from tenant_security.http import HttpError


PROFILES = {"GENERAL", "GROCERY", "AUTOMOTIVE", "PHARMACY", "HARDWARE", "FASHION", "CUSTOM"}
HOME_TEMPLATES = {"STANDARD", "GROCERY_QUICK_SHOPPING"}


def validate_discovery_configuration(discovery):
    if discovery is None:
        return
    allowed = {"version", "profile", "homeTemplate", "searchAliases"}
    if (not isinstance(discovery, dict) or set(discovery) - allowed
            or discovery.get("version") != 1 or discovery.get("profile") not in PROFILES
            or discovery.get("homeTemplate", "STANDARD") not in HOME_TEMPLATES
            or (discovery.get("homeTemplate") == "GROCERY_QUICK_SHOPPING"
                and discovery.get("profile") != "GROCERY")):
        raise HttpError(400, "Invalid discovery configuration", code="invalid_request")
    aliases = discovery.get("searchAliases", {})
    if (not isinstance(aliases, dict) or len(aliases) > 50
            or any(not isinstance(key, str) or not re.fullmatch(r"[^\s].{0,59}", key)
                   for key in aliases)
            or any(not isinstance(terms, list) or len(terms) > 20
                   or any(not isinstance(term, str) or not 1 <= len(term.strip()) <= 60
                          for term in terms)
                   for terms in aliases.values())):
        raise HttpError(400, "Invalid discovery search aliases", code="invalid_request")
