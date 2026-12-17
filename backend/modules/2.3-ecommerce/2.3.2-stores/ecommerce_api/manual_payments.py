"""Bounded declarations for manually verified store payment methods."""
import re
from tenant_security import HttpError


def validate_custom_methods(methods):
    if not isinstance(methods, list) or len(methods) > 10:
        raise HttpError(400, 'Invalid custom payment methods', code='invalid_request')
    ids = set()
    for item in methods:
        if (not isinstance(item, dict) or set(item) - {'id', 'name', 'instructions', 'enabled', 'fields', 'referenceFormat'}
                or not isinstance(item.get('id'), str) or not re.fullmatch(r'[a-z0-9-]{1,40}', item['id'])
                or item['id'] in ids or not isinstance(item.get('name'), str) or not 2 <= len(item['name'].strip()) <= 60
                or not isinstance(item.get('instructions'), str) or not 1 <= len(item['instructions'].strip()) <= 500
                or not isinstance(item.get('enabled'), bool) or item.get('referenceFormat', 'numeric') not in ('numeric', 'text')):
            raise HttpError(400, 'Invalid custom payment method', code='invalid_request')
        ids.add(item['id'])
        fields = item.get('fields', [])
        if not isinstance(fields, list) or len(fields) > 5:
            raise HttpError(400, 'Invalid manual payment fields', code='invalid_request')
        seen = set()
        for field in fields:
            if (not isinstance(field, dict) or set(field) != {'id', 'label', 'type', 'required'}
                    or not isinstance(field['id'], str) or not re.fullmatch(r'[a-z][a-z0-9_]{0,29}', field['id'])
                    or field['id'] in seen or not isinstance(field['label'], str) or not 2 <= len(field['label'].strip()) <= 60
                    or field['type'] not in ('text', 'tel') or not isinstance(field['required'], bool)):
                raise HttpError(400, 'Invalid manual payment field', code='invalid_request')
            seen.add(field['id'])


def declaration_fields(values):
    if (not isinstance(values, dict) or len(values) > 5
            or any(not isinstance(key, str) or not re.fullmatch(r'[a-z][a-z0-9_]{0,29}', key)
                   or not isinstance(value, str) or len(value) > 120
                   or any(ord(char) < 32 for char in value) for key, value in values.items())):
        raise HttpError(400, 'Invalid manual payment declaration', code='invalid_request')
    return {key: value.strip() for key, value in values.items()}
