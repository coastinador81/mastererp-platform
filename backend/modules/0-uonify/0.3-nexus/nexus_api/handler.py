import json
import logging
import os
import base64
import re
from uuid import UUID, uuid4

from .authority import AuthorityClient, AuthorityError
from .onboarding import OnboardingService
from .completion import CompletionService
from .checkout import CheckoutService
from .stripe_adapter import StripeAdapter, StripeError, StripeSettings
from .webhook import CHECKOUT_EVENT_TYPES, verified_stripe_event
from .provider_eligibility import provider_eligibility
from .paypal_client import PayPalError
from .paypal_handler import handle as handle_paypal

LOGGER = logging.getLogger(__name__)
LOGGER.setLevel(logging.INFO)


class HttpError(RuntimeError):
    def __init__(self, status, message, code):
        super().__init__(message); self.status = status; self.message = message; self.code = code


def api_response(status, body):
    return {'statusCode': status, 'headers': {'content-type': 'application/json',
            'cache-control': 'no-store'}, 'body': json.dumps(body, separators=(',', ':'))}


def parse_body(event):
    try:
        value = json.loads(event.get('body') or '{}')
    except (TypeError, ValueError) as error:
        raise HttpError(400, 'Invalid JSON body', 'invalid_request') from error
    if not isinstance(value, dict):
        raise HttpError(400, 'JSON object required', 'invalid_request')
    return value


def _header(event, name):
    return {k.lower(): v for k, v in (event.get('headers') or {}).items()}.get(name.lower())


def _claims(event):
    claims = event.get('requestContext', {}).get('authorizer', {}).get('jwt', {}).get('claims')
    if not isinstance(claims, dict) or not claims.get('iss') or not claims.get('sub'):
        raise HttpError(401, 'Verified JWT claims are required', code='unauthorized')
    return claims


def _validated_secret(data, mode):
    required = ('secret_key',) if mode == 'CHECKOUT' else \
        ('secret_key', 'state_hmac_secret') if mode != 'WEBHOOK' else ('secret_key', 'webhook_secret')
    if mode == 'CONNECT_EXISTING':
        required += ('connect_client_id',)
    if not isinstance(data, dict) or not all(isinstance(data.get(key), str) and data[key] for key in required):
        raise HttpError(503, 'Stripe todavía no está configurado correctamente en NEXUS para este entorno.',
                        code='provider_configuration_required')
    _stripe_environment(data)
    return data


def _stripe_environment(data):
    """Explicit deployment mode; replacing a DEV key must never enable live money."""
    configured = os.environ.get('NEXUS_STRIPE_MODE', 'test')
    key = data.get('secret_key') if isinstance(data, dict) else None
    match = re.fullmatch(r'(?:sk|rk)_(test|live)_[A-Za-z0-9]+', key) if isinstance(key, str) else None
    declared = data.get('environment') if isinstance(data, dict) else None
    if (configured not in ('test', 'live') or match is None or match.group(1) != configured
            or declared is not None and declared != configured
            or configured == 'live' and declared != 'live'):
        raise HttpError(503, 'La configuración de Stripe no coincide con el entorno autorizado de NEXUS.',
                        code='provider_configuration_required')
    return configured


def _secret(mode):
    import boto3
    value = boto3.client('secretsmanager').get_secret_value(SecretId=os.environ['NEXUS_STRIPE_SECRET_ARN'])
    data = json.loads(value['SecretString'])
    return _validated_secret(data, mode)


def _webhook_secrets(secret):
    values = [secret['webhook_secret']]
    checkout = secret.get('checkout_webhook_secret')
    if checkout is not None:
        if not isinstance(checkout, str) or not checkout:
            raise HttpError(503, 'Stripe todavía no está configurado correctamente en NEXUS para este entorno.',
                            code='provider_configuration_required')
        values.append(checkout)
    return tuple(dict.fromkeys(values))


def _request(event, authority):
    http = event.get('requestContext', {}).get('http', {})
    if http.get('method', '').upper() != 'POST' or not http.get('path', '').endswith('/onboarding'):
        raise HttpError(404, 'Route not found', code='not_found')
    company_id = (event.get('pathParameters') or {}).get('company_id')
    UUID(company_id or '')
    payload = parse_body(event)
    if payload.get('schema_version') != 'payment-provider-onboarding-v1' or payload.get('company_ref') != company_id \
            or payload.get('provider_code') != 'stripe' \
            or payload.get('setup_mode') not in ('CONNECT_EXISTING', 'CREATE_NEW') \
            or set(payload) != {'schema_version', 'company_ref', 'provider_code', 'setup_mode'}:
        raise HttpError(400, 'Invalid payment provider onboarding request', code='invalid_request')
    key = _header(event, 'idempotency-key')
    if not isinstance(key, str) or not 8 <= len(key) <= 128:
        raise HttpError(400, 'A valid Idempotency-Key is required', code='invalid_request')
    mode = payload['setup_mode']
    secret = _secret(mode)
    stripe = StripeAdapter(StripeSettings(secret['secret_key'], secret.get('connect_client_id', ''),
                                          os.environ['NEXUS_STRIPE_REDIRECT_URL'],
                                          os.environ['NEXUS_STRIPE_API_VERSION']))
    return OnboardingService(authority, stripe, secret['state_hmac_secret'].encode()).start(
        event, company_id, mode, key)


def _eligibility(event, authority):
    company_id = (event.get('pathParameters') or {}).get('company_id')
    UUID(company_id or '')
    return provider_eligibility(authority.company(event, company_id))


def _connection(event, authority):
    company_id = (event.get('pathParameters') or {}).get('company_id')
    UUID(company_id or '')
    value = authority.connection(event, company_id, 'STRIPE')
    return {'schema_version': 'payment-provider-connection-v1', **value}


def _resume(event, authority):
    company_id = (event.get('pathParameters') or {}).get('company_id')
    UUID(company_id or '')
    key = _header(event, 'idempotency-key')
    if not isinstance(key, str) or not 8 <= len(key) <= 128:
        raise HttpError(400, 'A valid Idempotency-Key is required', code='invalid_request')
    secret = _secret('CREATE_NEW')
    stripe = StripeAdapter(StripeSettings(secret['secret_key'], secret.get('connect_client_id', ''),
                                          os.environ['NEXUS_STRIPE_REDIRECT_URL'],
                                          os.environ['NEXUS_STRIPE_API_VERSION']))
    return OnboardingService(authority, stripe, secret['state_hmac_secret'].encode()).resume(
        event, company_id, key)


def _disconnect(event, authority):
    company_id = (event.get('pathParameters') or {}).get('company_id'); UUID(company_id or '')
    key = _header(event, 'idempotency-key'); payload = parse_body(event)
    version = payload.get('version')
    if set(payload) != {'version'} or not isinstance(version, int) or isinstance(version, bool) or version < 1 \
            or not isinstance(key, str) or not 8 <= len(key) <= 128:
        raise HttpError(400, 'Invalid provider disconnect request', 'invalid_request')
    context = authority.disconnect_context(event, company_id, 'STRIPE')
    if context.get('status') != 'DISCONNECTED' and context.get('version') != version:
        raise HttpError(409, 'Provider connection changed; refresh before disconnecting', 'stale_version')
    if context.get('status') != 'DISCONNECTED' and context.get('setup_mode') == 'CONNECT_EXISTING':
        secret = _secret('CONNECT_EXISTING')
        StripeAdapter(StripeSettings(secret['secret_key'], secret['connect_client_id'],
                      os.environ['NEXUS_STRIPE_REDIRECT_URL'],
                      os.environ['NEXUS_STRIPE_API_VERSION'])).deauthorize(context.get('provider_account_ref'))
    value = authority.disconnect(event, company_id, 'STRIPE', version, key)
    return {'schema_version': 'payment-provider-connection-v1', **value}


def _completion(event, authority):
    company_id = (event.get('pathParameters') or {}).get('company_id'); UUID(company_id or '')
    payload = parse_body(event)
    allowed = {'schema_version', 'company_ref', 'provider_code', 'state', 'authorization_code'}
    state = payload.get('state'); code = payload.get('authorization_code')
    if payload.get('schema_version') != 'payment-provider-onboarding-v1' \
            or payload.get('company_ref') != company_id or payload.get('provider_code') != 'stripe' \
            or set(payload) - allowed or not isinstance(state, str) or len(state) != 64 \
            or any(character not in '0123456789abcdef' for character in state) \
            or code is not None and (not isinstance(code, str) or not 3 <= len(code) <= 500):
        raise HttpError(400, 'Invalid payment provider completion request', 'invalid_request')
    key = _header(event, 'idempotency-key')
    if not isinstance(key, str) or not 8 <= len(key) <= 128:
        raise HttpError(400, 'A valid Idempotency-Key is required', 'invalid_request')
    secret = _secret('CONNECT_EXISTING' if code else 'CREATE_NEW')
    stripe = StripeAdapter(StripeSettings(secret['secret_key'], secret.get('connect_client_id', ''),
                                          os.environ['NEXUS_STRIPE_REDIRECT_URL'],
                                          os.environ['NEXUS_STRIPE_API_VERSION']))
    return CompletionService(authority, stripe).complete(event, company_id, state, code, key)


def _checkout(event, authority):
    payload = parse_body(event); key = _header(event, 'idempotency-key')
    if set(payload) != {'schema_version', 'order_id', 'domain'} \
            or payload.get('schema_version') != 'stripe-checkout-session-v1' \
            or not isinstance(key, str) or not 8 <= len(key) <= 128:
        raise HttpError(400, 'Invalid Stripe Checkout request', 'invalid_request')
    order_id = UUID(payload.get('order_id') or '')
    domain = payload.get('domain')
    if not isinstance(domain, str) or not 3 <= len(domain) <= 253 \
            or any(character not in 'abcdefghijklmnopqrstuvwxyz0123456789.-' for character in domain):
        raise HttpError(400, 'Invalid storefront domain', 'invalid_request')
    secret = _secret('CHECKOUT')
    stripe = StripeAdapter(StripeSettings(secret['secret_key'], '',
                                          os.environ['NEXUS_STRIPE_REDIRECT_URL'],
                                          os.environ['NEXUS_STRIPE_API_VERSION']))
    return CheckoutService(authority, stripe).start(event, domain, order_id, key)


def _checkout_status(event, authority):
    order_id = UUID((event.get('pathParameters') or {}).get('order_id') or '')
    return {'schema_version': 'stripe-checkout-status-v1',
            **authority.checkout_status(event, order_id)}


def _webhook(event, authority):
    raw = event.get('body') or ''
    if event.get('isBase64Encoded'):
        try: raw = base64.b64decode(raw, validate=True).decode()
        except (ValueError, UnicodeDecodeError) as error:
            raise HttpError(400, 'Invalid webhook body', 'invalid_request') from error
    secret = _secret('WEBHOOK')
    stripe_event = verified_stripe_event(raw, _header(event, 'stripe-signature'), _webhook_secrets(secret))
    if stripe_event['livemode'] != (_stripe_environment(secret) == 'live'):
        raise HttpError(400, 'Stripe mode mismatch', 'invalid_request')
    if stripe_event['event_type'] in CHECKOUT_EVENT_TYPES:
        return authority.checkout_webhook(stripe_event)
    stripe = StripeAdapter(StripeSettings(secret['secret_key'], secret.get('connect_client_id', ''),
                                          os.environ['NEXUS_STRIPE_REDIRECT_URL'],
                                          os.environ['NEXUS_STRIPE_API_VERSION']))
    closed = stripe_event['event_type'] == 'v2.core.account.closed'
    status = {'account_ref': stripe_event['account_ref'], 'charges_enabled': False,
              'payouts_enabled': False, 'details_submitted': False,
              'requirements_due_count': 1} if closed else stripe.account_status(stripe_event['account_ref'])
    status['livemode'] = stripe_event['livemode']
    return authority.webhook(stripe_event['account_ref'], stripe_event['event_id'],
                             stripe_event['event_type'], stripe_event['created_at'], status)


def lambda_handler(event, context):
    correlation = _header(event, 'x-correlation-id') or str(uuid4())
    try:
        path = event.get('requestContext', {}).get('http', {}).get('path', '')
        method = event.get('requestContext', {}).get('http', {}).get('method', '').upper()
        authority = AuthorityClient(os.environ['NEXUS_AUTHORITY_FUNCTION'])
        if '/nexus/payment-providers/paypal/' in path or '/storefront/payments/paypal/' in path or path.endswith('/nexus/webhooks/paypal'):
            return api_response(200, handle_paypal(event, authority))
        if method == 'POST' and path.endswith('/nexus/webhooks/stripe'):
            return api_response(200, _webhook(event, authority))
        _claims(event)
        tenant = _header(event, 'x-tenant-id')
        UUID(tenant or '')
        if method == 'POST' and path.endswith('/storefront/payments/stripe/sessions'):
            body = _checkout(event, authority)
        elif method == 'GET' and '/storefront/payments/stripe/orders/' in path:
            body = _checkout_status(event, authority)
        elif method == 'GET' and path.endswith('/nexus/payment-providers/stripe/connection'):
            body = _connection(event, authority)
        elif method == 'DELETE' and path.endswith('/nexus/payment-providers/stripe/connection'):
            body = _disconnect(event, authority)
        elif method == 'POST' and path.endswith('/nexus/payment-providers/stripe/connection/resume'):
            body = _resume(event, authority)
        elif method == 'GET' and path.endswith('/nexus/payment-providers'):
            body = _eligibility(event, authority)
        elif method == 'POST' and path.endswith('/onboarding/complete'):
            body = _completion(event, authority)
        else:
            body = _request(event, authority)
        return api_response(200, body)
    except HttpError as error:
        return api_response(error.status, {'error': {'code': error.code, 'message': error.message},
                                           'correlation_id': correlation})
    except (ValueError, TypeError):
        return api_response(400, {'error': {'code': 'invalid_request', 'message': 'Invalid request values'},
                                  'correlation_id': correlation})
    except PayPalError as error:
        status = 503 if error.code == 'provider_configuration_required' else 400 if error.code.startswith(('invalid_', 'unsupported_')) else 422 if error.code in {'provider_country_unsupported', 'paypal_consent_required'} else 502
        return api_response(status, {'error': {'code': error.code, 'message': error.code}, 'correlation_id': correlation})
    except (StripeError, AuthorityError) as error:
        LOGGER.exception('nexus_stripe_failed correlation_id=%s', correlation)
        code = error.code
        stripe_rejection = isinstance(error, StripeError) and str(error) in {
            'invalid_webhook_body', 'invalid_webhook_signature', 'expired_webhook_signature',
            'unsupported_webhook_event', 'invalid_webhook_event', 'invalid_authorization_code'}
        provider_rejection = code in ('provider_country_unsupported', 'provider_request_rejected')
        status = 503 if code == 'provider_configuration_required' else 400 if stripe_rejection or code == 'invalid_request' else 422 if provider_rejection else 403 if code == 'forbidden' \
            else 409 if code in ('conflict', 'stale_version', 'invalid_state') \
            else 404 if code == 'not_found' else 502
        return api_response(status, {'error': {'code': code, 'message': str(error)},
                                  'correlation_id': correlation})
    except Exception:
        LOGGER.exception('nexus_onboarding_failed correlation_id=%s', correlation)
        return api_response(500, {'error': {'code': 'internal_error', 'message': 'Provider onboarding failed'},
                                     'correlation_id': correlation})
