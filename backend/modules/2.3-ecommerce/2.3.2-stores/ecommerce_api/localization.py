"""Store locale configuration; no changes to authentication or permissions."""
import json
import re
from tenant_security.http import HttpError

LOCALES = frozenset(('es-ES', 'es-VE', 'pt-PT'))


def validate_localization(configuration):
    if 'localization' not in configuration:
        return
    value = configuration['localization']
    if (not isinstance(value, dict) or set(value) - {'baseLocale', 'enabledLocales', 'messages'}
            or not isinstance(value.get('baseLocale'), str)
            or value['baseLocale'] not in LOCALES):
        raise HttpError(400, 'Invalid store base language', code='invalid_store_localization')
    enabled = value.get('enabledLocales')
    if (not isinstance(enabled, list) or not 1 <= len(enabled) <= len(LOCALES)
            or any(not isinstance(locale, str) or locale not in LOCALES for locale in enabled)
            or len(set(enabled)) != len(enabled) or value['baseLocale'] not in enabled):
        raise HttpError(400, 'Enabled languages must include the store base language',
                        code='invalid_store_localization')
    messages = value.get('messages', {})
    if (not isinstance(messages, dict) or set(messages) - LOCALES
            or len(json.dumps(messages, ensure_ascii=False).encode('utf-8')) > 256 * 1024):
        raise HttpError(400, 'Invalid store translation catalog', code='invalid_store_localization')
    for entries in messages.values():
        if (not isinstance(entries, dict) or len(entries) > 500
                or any(not isinstance(key, str) or not re.fullmatch(r'storefront\.[a-f0-9]{20}', key)
                       or not isinstance(text, str) or not text.strip() or len(text) > 4000
                       for key, text in entries.items())):
            raise HttpError(400, 'Invalid store translation text', code='invalid_store_localization')
