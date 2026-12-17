"""Exact Decimal JSON numbers for Standard responses; no float conversion."""
from decimal import Decimal
import json
import base64


def parse_body_exact(event):
    from tenant_security.http import HttpError
    def invalid_constant(value):
        raise ValueError('Non-finite JSON number')
    try:
        raw = event.get('body') or '{}'
        if event.get('isBase64Encoded'):
            raw = base64.b64decode(raw, validate=True).decode('utf-8')
        value = json.loads(raw, parse_float=Decimal, parse_constant=invalid_constant)
        if not isinstance(value, dict):
            raise ValueError('Object required')
        return value
    except (ValueError, TypeError, UnicodeError):
        raise HttpError(400, 'Invalid JSON object', code='invalid_request') from None


def exact_json(value, *, _depth=0):
    if _depth > 64:
        raise ValueError('Response nesting exceeds contract')
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise ValueError('Non-finite response number')
        return str(value)
    if value is None or isinstance(value, (str, bool, int, float)):
        return json.dumps(value, ensure_ascii=False, allow_nan=False)
    if isinstance(value, (list, tuple)):
        return '[' + ','.join(exact_json(item, _depth=_depth + 1) for item in value) + ']'
    if isinstance(value, dict) and all(isinstance(key, str) for key in value):
        return '{' + ','.join(json.dumps(key, ensure_ascii=False) + ':' + exact_json(item, _depth=_depth + 1)
                              for key, item in value.items()) + '}'
    raise TypeError('Response requires canonical JSON-compatible values')


def standard_response(status, body=None):
    # Keep the canonical response headers/status; adapt only numeric encoding.
    from tenant_security.http import api_response
    response = api_response(status)
    response['body'] = exact_json(body if body is not None else {})
    return response


def standard_error(error, correlation_id):
    """Sanitized adapter errors; operational conflicts never become success."""
    from tenant_security.http import HttpError
    from .store import StorageConflict, StorageNotActive
    if isinstance(error, HttpError):
        status, code, message = error.status, error.code, error.message
    elif isinstance(error, PermissionError):
        status, code, message = 403, 'forbidden', 'Operation denied'
    elif isinstance(error, StorageNotActive):
        status, code, message = 503, 'storage_unavailable', 'Operational storage is not active'
    elif isinstance(error, StorageConflict):
        status, code, message = 409, 'conflict', 'The data changed; refresh before retrying'
    else:
        status, code, message = 500, 'internal_error', 'Request could not be completed'
    return standard_response(status, {'error': {'code': code, 'message': message}, 'correlation_id': correlation_id})
