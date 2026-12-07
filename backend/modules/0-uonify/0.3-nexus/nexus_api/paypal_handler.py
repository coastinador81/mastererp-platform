"""PayPal routes share the existing authenticated NEXUS authority."""
import base64
import json
import os
import re
from uuid import UUID
from .paypal_client import PayPalClient, PayPalError, PayPalSettings
from .paypal_onboarding import PayPalOnboarding
from .paypal_checkout import PayPalCheckout
from .paypal_webhook import verified_paypal_event


def configured_client():
    if os.environ.get('NEXUS_PAYPAL_ENABLED') != 'true' or not os.environ.get('NEXUS_PAYPAL_SECRET_ARN'):
        raise PayPalError('provider_configuration_required')
    import boto3
    raw = boto3.client('secretsmanager').get_secret_value(SecretId=os.environ['NEXUS_PAYPAL_SECRET_ARN'])
    try:
        secret = json.loads(raw['SecretString'])
        settings = PayPalSettings(**{key: secret[key] for key in (
            'client_id', 'client_secret', 'partner_merchant_id', 'attribution_id', 'webhook_id', 'environment')})
        state_secret = secret['state_hmac_secret'].encode()
    except (KeyError, TypeError, ValueError, AttributeError):
        raise PayPalError('provider_configuration_required') from None
    return PayPalClient(settings), state_secret


def handle(event, authority):
    from .handler import HttpError, _claims, _header, parse_body
    http = event.get('requestContext', {}).get('http', {})
    path, method = http.get('path', ''), http.get('method', '').upper()
    if method == 'POST' and path.endswith('/nexus/webhooks/paypal'):
        client, _ = configured_client()
        raw = event.get('body') or ''
        if event.get('isBase64Encoded'):
            raw = base64.b64decode(raw, validate=True).decode()
        return PayPalCheckout(authority, client).webhook(verified_paypal_event(raw, event.get('headers', {}), client))
    _claims(event)
    UUID(_header(event, 'x-tenant-id') or '')
    parameters = event.get('pathParameters') or {}
    if '/nexus/payment-providers/paypal/' in path:
        company = str(UUID(parameters.get('company_id') or ''))
        if method == 'GET' and path.endswith('/connection'):
            return {'schema_version': 'payment-provider-connection-v1',
                    **authority.paypal(event, 'read', company_id=company)}
        payload = parse_body(event)
        if method == 'DELETE' and path.endswith('/connection'):
            if set(payload) != {'version'} or type(payload['version']) is not int or payload['version'] < 1:
                raise ValueError('Invalid version')
            authority.paypal(event, 'disconnect', company_id=company, version=payload['version'])
            return {'schema_version': 'payment-provider-connection-v1',
                    **authority.paypal(event, 'read', company_id=company)}
        client, secret = configured_client()
        service = PayPalOnboarding(authority, client, secret, os.environ.get('NEXUS_PAYPAL_REDIRECT_URL', ''))
        if method == 'POST' and path.endswith('/onboarding'):
            key = _header(event, 'idempotency-key')
            if set(payload) != {'consent'} or not isinstance(key, str) or not 8 <= len(key) <= 128:
                raise ValueError('Invalid onboarding')
            return service.start(event, company, key, payload['consent'])
        if method == 'POST' and path.endswith('/connection/verify'):
            if set(payload) - {'state'} or ('state' in payload and not re.fullmatch('[a-f0-9]{64}', str(payload['state']))):
                raise ValueError('Invalid state')
            return service.verify(event, company, payload.get('state'))
    elif '/storefront/payments/paypal/' in path:
        if method == 'GET' and parameters.get('order_id'):
            return {'schema_version': 'paypal-checkout-status-v1', **authority.paypal_payment(
                event, 'status', order_id=str(UUID(parameters['order_id'])))}
        payload = parse_body(event)
        client, _ = configured_client()
        service = PayPalCheckout(authority, client)
        if method == 'POST' and path.endswith('/orders') and set(payload) == {'order_id', 'domain'}:
            if not isinstance(payload['domain'], str) or not re.fullmatch(r'[a-z0-9.-]{3,253}', payload['domain']):
                raise ValueError('Invalid domain')
            return service.start(event, str(UUID(payload['order_id'])), payload['domain'])
        if method == 'POST' and path.endswith('/capture') and not payload:
            return service.capture(event, str(UUID(parameters.get('order_id') or '')))
    raise HttpError(404, 'Route not found', 'not_found')
