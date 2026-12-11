"""International contact validation; banking payer formats remain separate."""
from copy import deepcopy
from threading import Lock
from time import monotonic
import re

import phonenumbers
from tenant_security.http import HttpError

_reference = None
_reference_until = 0
_reference_lock = Lock()


def normalize_phone(value, country=None):
    if (not isinstance(value, str) or len(value) > 80
            or not re.fullmatch(r'[+0-9\s().-]+', value)
            or country is not None and (not isinstance(country, str) or country not in phonenumbers.SUPPORTED_REGIONS)):
        raise HttpError(400, 'Revisa el teléfono y el país seleccionado.', code='invalid_profile_phone')
    try:
        number = phonenumbers.parse(value, country)
    except phonenumbers.NumberParseException:
        raise HttpError(400, 'No se pudo interpretar el teléfono. Revisa el país y los dígitos.', code='invalid_profile_phone') from None
    region = phonenumbers.region_code_for_number(number)
    valid = (not number.extension and phonenumbers.is_valid_number(number)
             and region in phonenumbers.SUPPORTED_REGIONS
             and (country is None or phonenumbers.is_valid_number_for_region(number, country)))
    if not valid:
        raise HttpError(400, 'El teléfono no es válido para el país seleccionado.', code='invalid_profile_phone')
    return phonenumbers.format_number(number, phonenumbers.PhoneNumberFormat.E164), region


def profile_country(profile):
    """Derived from the persisted E.164 contact, not an authentication identity."""
    if not profile.get('phone'):
        return None
    try:
        return phonenumbers.region_code_for_number(phonenumbers.parse(profile['phone'], None))
    except phonenumbers.NumberParseException:
        return None


def phone_countries(connection):
    # Only global public reference data is cached, never profile or tenant data.
    global _reference, _reference_until
    with _reference_lock:
        if _reference is None or monotonic() >= _reference_until:
            result = connection.execute('SELECT catalogo.paises_telefono_leer() value').fetchone()['value']
            if not result or not result.get('items'):
                raise HttpError(503, 'Los indicativos telefónicos no están disponibles.', code='phone_reference_unavailable')
            _reference = result
            _reference_until = monotonic() + 86400
        return deepcopy(_reference)
