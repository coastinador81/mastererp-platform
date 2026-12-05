"""Sandbox-only PayPal transport. Credentials are injected by NEXUS, never persisted."""
import base64
import json
import re
from dataclasses import dataclass, field
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener


class PayPalError(RuntimeError):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def identifier(value: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r'[A-Z0-9]{5,64}', value):
        raise PayPalError('invalid_paypal_reference')
    return value


@dataclass(frozen=True)
class PayPalSettings:
    client_id: str = field(repr=False)
    client_secret: str = field(repr=False)
    partner_merchant_id: str
    attribution_id: str
    webhook_id: str
    environment: str = 'sandbox'

    def __post_init__(self):
        if self.environment != 'sandbox':
            raise PayPalError('paypal_live_not_enabled')
        for value in (self.client_id, self.client_secret, self.attribution_id, self.webhook_id):
            if not isinstance(value, str) or not value or len(value) > 512 \
                    or any(ord(char) < 33 or ord(char) > 126 for char in value):
                raise PayPalError('provider_configuration_required')
        identifier(self.partner_merchant_id)


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Do not forward a bearer token or Basic credentials to redirect targets.
        return None


class PayPalClient:
    API = 'https://api-m.sandbox.paypal.com'

    def __init__(self, settings: PayPalSettings, opener=None):
        self.settings = settings
        self._access_token = None
        self.opener = opener or build_opener(_NoRedirect()).open

    def request(self, method: str, path: str, payload=None, *, merchant_id=None,
                request_id=None, query=None) -> dict:
        if method not in {'GET', 'POST'} or not re.fullmatch(r'/v[12]/[A-Za-z0-9/_-]+', path):
            raise PayPalError('invalid_paypal_request')
        if request_id is not None and not re.fullmatch(r'[A-Za-z0-9-]{1,38}', request_id):
            raise PayPalError('invalid_paypal_request_id')
        if query is not None and (set(query) != {'tracking_id'} or not isinstance(query['tracking_id'], str)
                                  or not re.fullmatch(r'[a-zA-Z0-9-]{1,127}', query['tracking_id'])):
            raise PayPalError('invalid_paypal_request')
        if query:
            path += '?' + urlencode(query)
        headers = {'Content-Type': 'application/json', 'Accept': 'application/json',
                   'PayPal-Partner-Attribution-Id': self.settings.attribution_id,
                   'Prefer': 'return=representation'}
        if merchant_id is not None:
            # PayPal's documented unsigned assertion identifies the consenting seller;
            # authentication still uses the platform's OAuth bearer token over TLS.
            encode = lambda value: base64.urlsafe_b64encode(
                json.dumps(value, separators=(',', ':')).encode()).decode().rstrip('=')
            headers['PayPal-Auth-Assertion'] = '.'.join((encode({'alg': 'none'}),
                encode({'iss': self.settings.client_id, 'payer_id': identifier(merchant_id)}), ''))
        if request_id:
            headers['PayPal-Request-Id'] = request_id
        headers['Authorization'] = f'Bearer {self._token()}'
        data = None if payload is None else json.dumps(payload, separators=(',', ':')).encode()
        return self._send(Request(self.API + path, data=data, method=method, headers=headers))

    def _token(self) -> str:
        if self._access_token is not None:
            return self._access_token
        credentials = base64.b64encode(
            f'{self.settings.client_id}:{self.settings.client_secret}'.encode()).decode()
        value = self._send(Request(self.API + '/v1/oauth2/token', method='POST',
            data=b'grant_type=client_credentials', headers={
                'Authorization': f'Basic {credentials}',
                'Content-Type': 'application/x-www-form-urlencoded'}))
        token = value.get('access_token')
        if not isinstance(token, str) or not re.fullmatch(r'[A-Za-z0-9._~+/-]+=*', token) \
                or value.get('token_type', '').lower() != 'bearer':
            raise PayPalError('invalid_paypal_token_response')
        self._access_token = token
        return token

    def _send(self, request: Request) -> dict:
        try:
            with self.opener(request, timeout=5) as response:
                raw = response.read(262145)
                if len(raw) > 262144:
                    raise PayPalError('invalid_paypal_response')
                value = json.loads(raw)
        except HTTPError as error:
            code = 'provider_request_rejected' if 400 <= error.code < 500 \
                and error.code != 429 else 'provider_unavailable'
            # Neither provider bodies nor the original exception escape to logs.
            raise PayPalError(code) from None
        except (OSError, ValueError):
            raise PayPalError('provider_unavailable') from None
        if not isinstance(value, dict):
            raise PayPalError('invalid_paypal_response')
        return value
