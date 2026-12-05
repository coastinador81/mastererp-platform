import json
import base64
import re
from dataclasses import dataclass
from urllib.error import HTTPError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen


class StripeError(RuntimeError):
    def __init__(self, code, message=None):
        super().__init__(message or code)
        self.code = code


@dataclass(frozen=True)
class StripeSettings:
    secret_key: str
    connect_client_id: str
    redirect_url: str
    api_version: str


class StripeAdapter:
    """Adaptador NEXUS. Nunca expone la secret key ni tokens OAuth."""

    CHECKOUT_METHODS = {
        'card': ('Tarjeta', 'synchronous'),
        'link': ('Link', 'synchronous'),
        'mb_way': ('MB WAY', 'asynchronous'),
        'multibanco': ('Multibanco', 'asynchronous'),
        'paypal': ('PayPal', 'asynchronous'),
        'sepa_debit': ('Débito SEPA', 'asynchronous'),
        'ideal': ('iDEAL', 'asynchronous'),
        'bancontact': ('Bancontact', 'asynchronous'),
    }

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
        return {'url': self.account_link(account_ref, state, f'{idempotency_key}:link'),
                'account_ref': account_ref}

    def account_link(self, account_ref, state, idempotency_key):
        refresh = f"{self.settings.redirect_url}?{urlencode({'state': state, 'stripe_flow': 'refresh'})}"
        returned = f"{self.settings.redirect_url}?{urlencode({'state': state, 'stripe_flow': 'return'})}"
        link = self._form('https://api.stripe.com/v1/account_links', {
            'account': account_ref, 'refresh_url': refresh, 'return_url': returned,
            'type': 'account_onboarding',
        }, idempotency_key)
        url = link.get('url')
        if not isinstance(url, str) or not url.startswith('https://'):
            raise StripeError('invalid_account_link_response')
        return url

    def exchange_code(self, code):
        if not isinstance(code, str) or not 3 <= len(code) <= 500:
            raise StripeError('invalid_authorization_code')
        credentials = base64.b64encode(f'{self.settings.secret_key}:'.encode()).decode()
        request = Request('https://connect.stripe.com/oauth/token',
                          data=urlencode({'code': code, 'grant_type': 'authorization_code'}).encode(),
                          method='POST', headers={'Authorization': f'Basic {credentials}',
                          'Content-Type': 'application/x-www-form-urlencoded'})
        value = self._send(request)
        account_ref = value.get('stripe_user_id')
        if not isinstance(account_ref, str) or not account_ref.startswith('acct_'):
            raise StripeError('invalid_oauth_response')
        return account_ref

    def deauthorize(self, account_ref):
        if not isinstance(account_ref, str) or not account_ref.startswith('acct_'):
            raise StripeError('invalid_account_reference')
        value = self._form('https://connect.stripe.com/oauth/deauthorize', {
            'client_id': self.settings.connect_client_id, 'stripe_user_id': account_ref,
        }, '')
        if value.get('stripe_user_id') != account_ref:
            raise StripeError('invalid_oauth_response')

    def account_status(self, account_ref):
        if not isinstance(account_ref, str) or not account_ref.startswith('acct_'):
            raise StripeError('invalid_account_reference')
        value = self._send(Request(f'https://api.stripe.com/v1/accounts/{quote(account_ref, safe="")}',
                                   headers=self._headers('', 'application/json')))
        requirements = value.get('requirements') if isinstance(value.get('requirements'), dict) else {}
        due = set(requirements.get('currently_due') or ()) | set(requirements.get('past_due') or ())
        status = {'account_ref': account_ref, 'country_code': value.get('country'), 'charges_enabled': value.get('charges_enabled') is True,
                  'payouts_enabled': value.get('payouts_enabled') is True,
                  'details_submitted': value.get('details_submitted') is True,
                  'requirements_due_count': len(due)}
        try:
            status['payment_methods'] = self.payment_methods(account_ref)
        except StripeError:
            # Capability discovery must never disconnect an otherwise healthy
            # account. Preserve the last persisted snapshot and retry on the
            # next account event.
            pass
        return status

    def payment_methods(self, account_ref):
        if not isinstance(account_ref, str) or not account_ref.startswith('acct_'):
            raise StripeError('invalid_account_reference')
        value = self._send(Request(
            'https://api.stripe.com/v1/payment_method_configurations?active=true&limit=100',
            headers=self._headers('', 'application/json', account_ref)))
        configurations = value.get('data')
        if not isinstance(configurations, list):
            raise StripeError('invalid_stripe_response')
        active = [item for item in configurations if isinstance(item, dict) and item.get('active') is True]
        configuration = next((item for item in active if item.get('is_default') is True),
                             active[0] if active else None)
        if configuration is None:
            return []
        methods = []
        for code, (label, settlement) in self.CHECKOUT_METHODS.items():
            method = configuration.get(code)
            preference = method.get('display_preference') if isinstance(method, dict) else None
            if isinstance(method, dict) and method.get('available') is True \
                    and isinstance(preference, dict) and preference.get('value') == 'on':
                methods.append({'code': code, 'label': label, 'settlement': settlement})
        return methods

    def create_checkout_session(self, account_ref, payment, success_url, cancel_url, idempotency_key):
        if not isinstance(account_ref, str) or not account_ref.startswith('acct_'):
            raise StripeError('invalid_account_reference')
        if not isinstance(payment, dict) or not isinstance(payment.get('amount_minor'), int) \
                or isinstance(payment['amount_minor'], bool) or payment['amount_minor'] <= 0 \
                or not re.fullmatch(r'[a-z]{3}', str(payment.get('currency', ''))):
            raise StripeError('invalid_checkout_payment')
        methods = payment.get('payment_methods')
        if not isinstance(methods, list) or not methods or len(methods) > 10 \
                or any(method not in self.CHECKOUT_METHODS for method in methods):
            raise StripeError('invalid_checkout_payment_methods')
        self.validate_checkout_jurisdiction(account_ref, payment)
        payload = {
            'mode': 'payment', 'success_url': success_url, 'cancel_url': cancel_url,
            'client_reference_id': str(payment['attempt_id']),
            'metadata[attempt_id]': str(payment['attempt_id']),
            'metadata[order_id]': str(payment['order_id']),
            'line_items[0][quantity]': '1',
            'line_items[0][price_data][currency]': payment['currency'],
            'line_items[0][price_data][unit_amount]': str(payment['amount_minor']),
            'line_items[0][price_data][product_data][name]': f"Pedido {payment['order_number']}",
        }
        for index, method in enumerate(methods):
            payload[f'allowed_payment_method_types[{index}]'] = method
        value = self._form('https://api.stripe.com/v1/checkout/sessions', payload,
                           idempotency_key, account_ref=account_ref)
        session_id, url = value.get('id'), value.get('url')
        if not isinstance(session_id, str) or not session_id.startswith('cs_') \
                or not isinstance(url, str) or not url.startswith('https://checkout.stripe.com/'):
            raise StripeError('invalid_checkout_session_response')
        return {'session_id': session_id, 'url': url}

    def validate_checkout_jurisdiction(self, account_ref, payment):
        """Use the legal country from SQL and fresh provider evidence before charging."""
        country = payment.get('country_code')
        if not isinstance(country, str) or not re.fullmatch(r'[A-Z]{2}', country):
            raise StripeError('invalid_checkout_jurisdiction')
        account = self._send(Request(
            f'https://api.stripe.com/v1/accounts/{quote(account_ref, safe="")}',
            headers=self._headers('', 'application/json')))
        if account.get('id') != account_ref or account.get('country') != country:
            raise StripeError('provider_country_mismatch')
        if account.get('charges_enabled') is not True:
            raise StripeError('provider_charges_disabled')
        spec = self._send(Request(f'https://api.stripe.com/v1/country_specs/{country}',
                                 headers=self._headers('', 'application/json')))
        currencies = spec.get('supported_payment_currencies')
        if spec.get('id') != country or not isinstance(currencies, list):
            raise StripeError('invalid_country_spec')
        if payment['currency'] not in currencies:
            raise StripeError('unsupported_checkout_currency')
        # Stripe Checkout dynamically intersects allowed methods with currency,
        # account capabilities and customer eligibility; never force EUR methods.

    def _headers(self, key, content_type, account_ref=None):
        headers = {'Authorization': f'Bearer {self.settings.secret_key}',
                   'Stripe-Version': self.settings.api_version, 'Content-Type': content_type}
        if key: headers['Idempotency-Key'] = key
        if account_ref: headers['Stripe-Account'] = account_ref
        return headers

    def _send(self, request):
        try:
            with self.opener(request, timeout=8) as response:
                value = json.loads(response.read())
        except HTTPError as error:
            raise self._http_error(error) from error
        except (OSError, ValueError) as error:
            raise StripeError('provider_unavailable',
                              'Stripe no está disponible temporalmente. Intenta nuevamente.') from error
        if not isinstance(value, dict):
            raise StripeError('invalid_stripe_response')
        return value

    @staticmethod
    def _http_error(error):
        try:
            value = json.loads(error.read())
        except (OSError, TypeError, ValueError):
            value = {}
        detail = value.get('error') if isinstance(value, dict) else None
        detail = detail if isinstance(detail, dict) else {}
        provider_code = detail.get('code') if isinstance(detail.get('code'), str) else ''
        parameter = detail.get('param') if isinstance(detail.get('param'), str) else ''
        country_rejected = provider_code in {'country_unsupported', 'invalid_country'} \
            or parameter == 'identity.country' or parameter.endswith('[country]')
        if error.code == 400 and country_rejected:
            return StripeError(
                'provider_country_unsupported',
                'Stripe no permite crear una cuenta conectada para el país legal configurado en esta empresa.',
            )
        if 400 <= error.code < 500:
            return StripeError(
                'provider_request_rejected',
                'Stripe rechazó la configuración de esta empresa. Revisa sus datos legales e inténtalo nuevamente.',
            )
        return StripeError('provider_unavailable',
                           'Stripe no está disponible temporalmente. Intenta nuevamente.')

    def _json(self, url, payload, key):
        return self._send(Request(url, data=json.dumps(payload).encode(), method='POST',
                                  headers=self._headers(key, 'application/json')))

    def _form(self, url, payload, key, account_ref=None):
        return self._send(Request(url, data=urlencode(payload).encode(), method='POST',
                                  headers=self._headers(key, 'application/x-www-form-urlencoded', account_ref)))
