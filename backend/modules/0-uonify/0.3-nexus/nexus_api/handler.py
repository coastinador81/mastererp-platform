import json
import logging
import os
from uuid import UUID, uuid4

from .authority import AuthorityClient, AuthorityError
from .onboarding import OnboardingService
from .stripe_adapter import StripeAdapter, StripeError, StripeSettings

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
    required = ('secret_key', 'state_hmac_secret')
    if mode == 'CONNECT_EXISTING':
        required += ('connect_client_id',)
    if not isinstance(data, dict) or not all(isinstance(data.get(key), str) and data[key] for key in required):
        raise HttpError(503, 'Stripe todavía no está configurado en NEXUS. Configura Stripe Connect en DEV y vuelve a intentarlo.',
                        code='provider_configuration_required')
    return data


def _secret(mode):
    import boto3
    value = boto3.client('secretsmanager').get_secret_value(SecretId=os.environ['NEXUS_STRIPE_SECRET_ARN'])
    data = json.loads(value['SecretString'])
    return _validated_secret(data, mode)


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


def lambda_handler(event, context):
    correlation = _header(event, 'x-correlation-id') or str(uuid4())
    try:
        _claims(event)
        tenant = _header(event, 'x-tenant-id')
        UUID(tenant or '')
        body = _request(event, AuthorityClient(os.environ['NEXUS_AUTHORITY_FUNCTION']))
        return api_response(200, body)
    except HttpError as error:
        return api_response(error.status, {'error': {'code': error.code, 'message': error.message},
                                           'correlation_id': correlation})
    except (ValueError, TypeError):
        return api_response(400, {'error': {'code': 'invalid_request', 'message': 'Invalid request values'},
                                  'correlation_id': correlation})
    except (StripeError, AuthorityError) as error:
        LOGGER.exception('nexus_stripe_failed correlation_id=%s', correlation)
        code = error.code if isinstance(error, AuthorityError) else 'provider_unavailable'
        status = 403 if code == 'forbidden' else 409 if code in ('conflict', 'stale_version') else 404 if code == 'not_found' else 502
        return api_response(status, {'error': {'code': code, 'message': str(error)},
                                  'correlation_id': correlation})
    except Exception:
        LOGGER.exception('nexus_onboarding_failed correlation_id=%s', correlation)
        return api_response(500, {'error': {'code': 'internal_error', 'message': 'Provider onboarding failed'},
                                     'correlation_id': correlation})
