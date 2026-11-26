import hashlib
import hmac
import json
import time

from .stripe_adapter import StripeError


ALLOWED_EVENT_TYPES = {'account.updated', 'capability.updated'}


def verified_stripe_event(raw_body, signature, secret, now=None):
    if not isinstance(raw_body, str) or len(raw_body.encode()) > 131072:
        raise StripeError('invalid_webhook_body')
    if not all(isinstance(value, str) and value for value in (signature, secret)):
        raise StripeError('invalid_webhook_signature')
    values = {}
    for item in signature.split(','):
        key, separator, value = item.partition('=')
        if separator: values.setdefault(key, []).append(value)
    try:
        timestamp = int(values['t'][0])
    except (KeyError, ValueError, IndexError) as error:
        raise StripeError('invalid_webhook_signature') from error
    current = int(time.time() if now is None else now)
    if abs(current - timestamp) > 300:
        raise StripeError('expired_webhook_signature')
    expected = hmac.new(secret.encode(), f'{timestamp}.{raw_body}'.encode(), hashlib.sha256).hexdigest()
    if not any(hmac.compare_digest(expected, candidate) for candidate in values.get('v1', ())):
        raise StripeError('invalid_webhook_signature')
    try:
        event = json.loads(raw_body)
    except (TypeError, ValueError) as error:
        raise StripeError('invalid_webhook_body') from error
    if not isinstance(event, dict) or event.get('type') not in ALLOWED_EVENT_TYPES:
        raise StripeError('unsupported_webhook_event')
    event_id, created = event.get('id'), event.get('created')
    resource = (event.get('data') or {}).get('object')
    account_ref = event.get('account') or (resource.get('account') if isinstance(resource, dict) else None)
    if not isinstance(event_id, str) or not 8 <= len(event_id) <= 200 \
            or not isinstance(created, int) or created <= 0 \
            or not isinstance(account_ref, str) or not account_ref.startswith('acct_'):
        raise StripeError('invalid_webhook_event')
    return {'event_id': event_id, 'event_type': event['type'], 'created': created,
            'account_ref': account_ref, 'livemode': event.get('livemode') is True}
