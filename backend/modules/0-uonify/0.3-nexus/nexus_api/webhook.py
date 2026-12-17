import hashlib
import hmac
import json
import re
import time
from datetime import datetime, timezone

from .stripe_adapter import StripeError


V1_EVENT_TYPES = {'account.updated', 'capability.updated'}
V2_EVENT_TYPES = {
    'v2.core.account.created',
    'v2.core.account.updated',
    'v2.core.account.closed',
    'v2.core.account[configuration.merchant].capability_status_updated',
    'v2.core.account[configuration.merchant].updated',
    'v2.core.account[requirements].updated',
}
CHECKOUT_EVENT_TYPES = {
    'checkout.session.completed',
    'checkout.session.async_payment_succeeded',
    'checkout.session.async_payment_failed',
}
ALLOWED_EVENT_TYPES = V1_EVENT_TYPES | V2_EVENT_TYPES | CHECKOUT_EVENT_TYPES


def _created_at(value):
    if isinstance(value, int) and value > 0:
        return datetime.fromtimestamp(value, timezone.utc).isoformat()
    if isinstance(value, str) and 10 <= len(value) <= 40:
        try:
            parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
        except ValueError as error:
            raise StripeError('invalid_webhook_event') from error
        if parsed.tzinfo is not None:
            return parsed.astimezone(timezone.utc).isoformat()
    raise StripeError('invalid_webhook_event')


def _account_reference(event):
    if event.get('type') in V2_EVENT_TYPES:
        related = event.get('related_object')
        account_ref = related.get('id') if isinstance(related, dict) else None
        object_type = related.get('type') if isinstance(related, dict) else None
        if event.get('object') != 'v2.core.event' or object_type != 'v2.core.account':
            raise StripeError('invalid_webhook_event')
        return account_ref
    resource = (event.get('data') or {}).get('object')
    return event.get('account') or (resource.get('account') if isinstance(resource, dict) else None)


def verified_stripe_event(raw_body, signature, secret, now=None):
    if not isinstance(raw_body, str) or len(raw_body.encode()) > 131072:
        raise StripeError('invalid_webhook_body')
    secrets = (secret,) if isinstance(secret, str) else secret
    if not isinstance(signature, str) or not signature or not isinstance(secrets, (tuple, list)) \
            or not secrets or not all(isinstance(value, str) and value for value in secrets):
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
    signed_payload = f'{timestamp}.{raw_body}'.encode()
    expected = [hmac.new(value.encode(), signed_payload, hashlib.sha256).hexdigest() for value in secrets]
    if not any(hmac.compare_digest(digest, candidate) for digest in expected
               for candidate in values.get('v1', ())):
        raise StripeError('invalid_webhook_signature')
    try:
        event = json.loads(raw_body)
    except (TypeError, ValueError) as error:
        raise StripeError('invalid_webhook_body') from error
    if not isinstance(event, dict) or event.get('type') not in ALLOWED_EVENT_TYPES:
        raise StripeError('unsupported_webhook_event')
    if type(event.get('livemode')) is not bool:
        raise StripeError('invalid_webhook_event')
    event_id, created = event.get('id'), event.get('created')
    account_ref = _account_reference(event)
    if not isinstance(event_id, str) or not 8 <= len(event_id) <= 200 \
            or not isinstance(account_ref, str) or not account_ref.startswith('acct_'):
        raise StripeError('invalid_webhook_event')
    result = {'event_id': event_id, 'event_type': event['type'], 'created_at': _created_at(created),
              'account_ref': account_ref, 'livemode': event['livemode']}
    if event['type'] in CHECKOUT_EVENT_TYPES:
        resource = (event.get('data') or {}).get('object')
        payment_status = resource.get('payment_status') if isinstance(resource, dict) else None
        expected_status = ('paid' if event['type'] == 'checkout.session.async_payment_succeeded'
                           else 'unpaid' if event['type'] == 'checkout.session.async_payment_failed'
                           else None)
        if not isinstance(resource, dict) or not isinstance(resource.get('id'), str) \
                or not resource['id'].startswith('cs_') or payment_status not in {'paid', 'unpaid'} \
                or (expected_status is not None and payment_status != expected_status) \
                or not isinstance(resource.get('amount_total'), int) or resource['amount_total'] <= 0 \
                or not isinstance(resource.get('currency'), str) or not re.fullmatch(r'[a-z]{3}', resource['currency']):
            raise StripeError('invalid_webhook_event')
        result.update({'session_id': resource['id'], 'payment_status': payment_status,
                       'amount_total': resource['amount_total'], 'currency': resource['currency']})
    return result
