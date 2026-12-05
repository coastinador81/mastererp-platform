"""Official postback verification only; no mutation or payment confirmation here."""
import json
from urllib.parse import urlsplit

from .paypal_client import PayPalClient, PayPalError


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate JSON key')
        result[key] = value
    return result


def verified_paypal_event(raw_body: str, headers: dict, client: PayPalClient) -> dict:
    if not isinstance(raw_body, str) or len(raw_body.encode()) > 131072:
        raise PayPalError('invalid_webhook_body')
    if not isinstance(headers, dict) or any(not isinstance(key, str) for key in headers):
        raise PayPalError('invalid_webhook_signature')
    normalized = {key.lower(): value for key, value in headers.items()}
    if len(normalized) != len(headers):
        raise PayPalError('invalid_webhook_signature')
    mapping = {'auth_algo': 'paypal-auth-algo', 'cert_url': 'paypal-cert-url',
               'transmission_id': 'paypal-transmission-id',
               'transmission_sig': 'paypal-transmission-sig',
               'transmission_time': 'paypal-transmission-time'}
    proof = {field: normalized.get(header) for field, header in mapping.items()}
    if any(not isinstance(value, str) or not value or len(value) > 4096
           for value in proof.values()):
        raise PayPalError('invalid_webhook_signature')
    try:
        cert = urlsplit(proof['cert_url'])
        if cert.scheme != 'https' or cert.netloc != 'api.sandbox.paypal.com' \
                or not cert.path.startswith('/v1/notifications/certs/') or cert.query or cert.fragment:
            raise ValueError()
        event = json.loads(raw_body, object_pairs_hook=_unique_object)
        if not isinstance(event, dict) or not isinstance(event.get('id'), str) \
                or not 1 <= len(event['id']) <= 200 or not isinstance(event.get('event_type'), str) \
                or not isinstance(event.get('resource'), dict):
            raise ValueError()
    except (TypeError, ValueError):
        raise PayPalError('invalid_webhook_body') from None
    result = client.request('POST', '/v1/notifications/verify-webhook-signature', {
        **proof, 'webhook_id': client.settings.webhook_id, 'webhook_event': event,
    })
    if result.get('verification_status') != 'SUCCESS':
        raise PayPalError('invalid_webhook_signature')
    # Internal verified envelope, not a public response/log or a canonical payment.
    # The future reconciler must resolve ownership from stored external references.
    return event
