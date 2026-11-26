import json
from dataclasses import dataclass
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


class StripeError(RuntimeError):
    pass


@dataclass(frozen=True)
class StripeSettings:
    secret_key: str
    connect_client_id: str
    redirect_url: str
    api_version: str = '2026-11-18.preview'


class StripeAdapter:
    """Adaptador NEXUS. Nunca expone la secret key ni tokens OAuth."""

    def __init__(self, settings: StripeSettings, opener=urlopen):
        self.settings = settings
        self.opener = opener

    def start(self, mode, state, company, idempotency_key):
        if mode == 'CONNECT_EXISTING':
            query = urlencode({
                'response_type': 'code', 'client_id': self.settings.connect_client_id,
                'scope': 'read_write', 'state': state,
                'redirect_uri': self.settings.redirect_url,
            })
            return {'url': f'https://connect.stripe.com/oauth/authorize?{query}', 'account_ref': None}
        if mode != 'CREATE_NEW':
            raise StripeError('unsupported_setup_mode')
        account = self._json('https://api.stripe.com/v2/core/accounts', {
            'display_name': company['legal_name'],
            'dashboard': 'full',
            'identity': {'business_details': {'registered_name': company['legal_name']},
                         'country': company['country_code'].lower(), 'entity_type': 'company'},
            'configuration': {'merchant': {'capabilities': {'card_payments': {'requested': True}}}},
            'defaults': {'currency': company['currency_code'].lower(),
                         'responsibilities': {'fees_collector': 'stripe', 'losses_collector': 'stripe'}},
            'include': ['configuration.merchant', 'identity', 'requirements'],
        }, idempotency_key)
        account_ref = account.get('id')
        if not isinstance(account_ref, str) or not account_ref.startswith('acct_'):
            raise StripeError('invalid_account_response')
        callback = f"{self.settings.redirect_url}?{urlencode({'state': state})}"
        link = self._form('https://api.stripe.com/v1/account_links', {
            'account': account_ref, 'refresh_url': callback, 'return_url': callback,
            'type': 'account_onboarding',
        }, f'{idempotency_key}:link')
        url = link.get('url')
        if not isinstance(url, str) or not url.startswith('https://'):
            raise StripeError('invalid_account_link_response')
        return {'url': url, 'account_ref': account_ref}

    def _headers(self, key, content_type):
        return {'Authorization': f'Bearer {self.settings.secret_key}', 'Stripe-Version': self.settings.api_version,
                'Idempotency-Key': key, 'Content-Type': content_type}

    def _send(self, request):
        try:
            with self.opener(request, timeout=8) as response:
                value = json.loads(response.read())
        except (HTTPError, OSError, ValueError) as error:
            raise StripeError('stripe_request_failed') from error
        if not isinstance(value, dict):
            raise StripeError('invalid_stripe_response')
        return value

    def _json(self, url, payload, key):
        return self._send(Request(url, data=json.dumps(payload).encode(), method='POST',
                                  headers=self._headers(key, 'application/json')))

    def _form(self, url, payload, key):
        return self._send(Request(url, data=urlencode(payload).encode(), method='POST',
                                  headers=self._headers(key, 'application/x-www-form-urlencoded')))
