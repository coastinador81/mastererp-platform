"""Orders v2 sandbox adapter; not routed until the PayPal authority exists.

`payment` must come from an authorized, persisted attempt, never from an HTTP
body. This adapter validates provider evidence; it does not grant permissions,
mark an order paid, or replace transactional deduplication.
"""
import json
import re
from decimal import Decimal, InvalidOperation
from typing import Any, Mapping
from urllib.parse import urlsplit
from uuid import NAMESPACE_URL, UUID, uuid5

from .payment_provider import CheckoutRedirect
from .provider_eligibility import PAYPAL_CHECKOUT_CURRENCIES, PAYPAL_ZERO_DECIMAL
from .paypal_client import PayPalClient, PayPalError, identifier


class PayPalAdapter:
    # Presentment currency is the persisted order currency, never a conversion.
    CURRENCIES = PAYPAL_CHECKOUT_CURRENCIES

    def __init__(self, client: PayPalClient):
        self.client = client

    def initiate(self, payment: Mapping[str, Any], success_url: str,
                 cancel_url: str, idempotency_key: str) -> CheckoutRedirect:
        self._validate(payment)
        for url in (success_url, cancel_url):
            self._return_url(url, payment['domain'])
        # A new browser key must not create a second provider order for an attempt.
        request_id = self.request_id(payment, 'create')
        value = self.client.request('GET', '/v2/checkout/orders/' + identifier(payment['external_id']),
            merchant_id=payment['provider_account_ref']) if payment.get('external_id') else self.client.request('POST', '/v2/checkout/orders', {
            'intent': 'CAPTURE',
            'purchase_units': [{
                'reference_id': payment['attempt_id'], 'custom_id': payment['order_id'],
                'payee': {'merchant_id': payment['provider_account_ref']},
                'amount': self._amount(payment),
            }],
            'payment_source': {'paypal': {'experience_context': {
                'user_action': 'PAY_NOW', 'return_url': success_url, 'cancel_url': cancel_url,
            }}},
        }, merchant_id=payment['provider_account_ref'], request_id=request_id)
        external_id = identifier(value.get('id'))
        self._match_order(value, payment, external_id)
        if value.get('status') not in {'CREATED', 'PAYER_ACTION_REQUIRED', 'APPROVED'}:
            raise PayPalError('paypal_order_not_actionable')
        links = value.get('links')
        if not isinstance(links, list):
            raise PayPalError('invalid_paypal_approval_url')
        for link in links:
            if isinstance(link, dict) and link.get('rel') in {'payer-action', 'approve'}:
                url = link.get('href')
                self._return_url(url, 'www.sandbox.paypal.com')
                return CheckoutRedirect('paypal', external_id, url)
        raise PayPalError('invalid_paypal_approval_url')

    def capture(self, payment: Mapping[str, Any], external_id: str, *, allow_capture=True) -> dict:
        """Resolve the persisted external ID and reconcile before attempting capture."""
        self._validate(payment)
        identifier(external_id)
        value = self.client.request('GET', f'/v2/checkout/orders/{external_id}',
                                    merchant_id=payment['provider_account_ref'])
        self._match_order(value, payment, external_id)
        if value.get('status') == 'APPROVED':
            if not allow_capture:
                raise PayPalError('paypal_capture_not_allowed')
            value = self.client.request('POST', f'/v2/checkout/orders/{external_id}/capture', {},
                merchant_id=payment['provider_account_ref'], request_id=self.request_id(payment, 'capture'))
            self._match_order(value, payment, external_id)
        elif value.get('status') != 'COMPLETED':
            raise PayPalError('paypal_order_not_approved')
        return self._capture_result(value, payment, external_id)

    @classmethod
    def request_id(cls, payment: Mapping[str, Any], operation: str) -> str:
        cls._validate(payment)
        if operation not in {'create', 'capture'}:
            raise PayPalError('invalid_paypal_operation')
        values = [str(UUID(payment[key])) for key in
                  ('tenant_id', 'company_id', 'store_id', 'order_id', 'attempt_id')]
        return str(uuid5(NAMESPACE_URL, json.dumps(['nexus.paypal.sandbox.v1', operation, *values])))

    @classmethod
    def _validate(cls, payment):
        try:
            for key in ('tenant_id', 'company_id', 'store_id', 'order_id', 'attempt_id'):
                UUID(payment[key])
            identifier(payment['provider_account_ref'])
            if type(payment['amount_minor']) is not int or not 0 < payment['amount_minor'] <= 99999999999:
                raise ValueError()
            if payment['currency'] not in cls.CURRENCIES:
                raise PayPalError('unsupported_paypal_currency')
            if not isinstance(payment['domain'], str) or not re.fullmatch(
                    r'[a-z0-9](?:[a-z0-9.-]{1,251}[a-z0-9])?', payment['domain']):
                raise ValueError()
        except (KeyError, TypeError, ValueError, AttributeError):
            raise PayPalError('invalid_checkout_payment') from None

    @staticmethod
    def _amount(payment):
        amount = payment['amount_minor']
        return {'currency_code': payment['currency'], 'value': str(amount) if payment['currency'] in PAYPAL_ZERO_DECIMAL else f'{amount // 100}.{amount % 100:02d}'}

    @staticmethod
    def _return_url(url, domain):
        try:
            if not isinstance(url, str) or len(url) > 2048 or any(ord(c) <= 32 for c in url):
                raise ValueError()
            parsed = urlsplit(url)
            if parsed.scheme != 'https' or parsed.netloc != domain or parsed.username \
                    or parsed.password or parsed.fragment:
                raise ValueError()
        except (TypeError, ValueError):
            raise PayPalError('invalid_paypal_redirect') from None

    @classmethod
    def _match_order(cls, value, payment, external_id):
        try:
            units = value['purchase_units']
            if value['id'] != external_id or value['intent'] != 'CAPTURE' \
                    or not isinstance(units, list) or len(units) != 1:
                raise ValueError()
            unit = units[0]
            if unit['payee']['merchant_id'] != payment['provider_account_ref'] \
                    or unit['reference_id'] != payment['attempt_id'] \
                    or unit['custom_id'] != payment['order_id']:
                raise ValueError()
            cls._match_amount(unit['amount'], payment)
        except (KeyError, TypeError, ValueError, IndexError, AttributeError):
            raise PayPalError('paypal_order_mismatch') from None

    @staticmethod
    def _match_amount(amount, payment):
        if not isinstance(amount, dict):
            raise ValueError()
        raw = amount.get('value')
        if amount.get('currency_code') != payment['currency'] or not isinstance(raw, str) \
                or not re.fullmatch(r'[0-9]{1,10}(\.[0-9]{1,2})?', raw):
            raise ValueError()
        try:
            factor = 1 if payment['currency'] in PAYPAL_ZERO_DECIMAL else 100
            if (factor == 1 and '.' in raw) or Decimal(raw) * factor != payment['amount_minor']:
                raise ValueError()
        except InvalidOperation:
            raise ValueError() from None

    @classmethod
    def _capture_result(cls, value, payment, external_id):
        try:
            captures = value['purchase_units'][0]['payments']['captures']
            if not isinstance(captures, list) or len(captures) != 1:
                raise ValueError()
            capture = captures[0]
            capture_id = identifier(capture['id'])
            cls._match_amount(capture['amount'], payment)
            status = capture['status']
            canonical = {'COMPLETED': 'PAID', 'PENDING': 'PROCESSING',
                         'DECLINED': 'FAILED', 'DENIED': 'FAILED'}.get(status)
            if canonical is None or (canonical == 'PAID' and capture.get('final_capture') is not True):
                raise ValueError()
            return {'provider_code': 'paypal', 'method': 'paypal', 'external_id': external_id,
                    'capture_id': capture_id, 'provider_status': status, 'status': canonical,
                    'amount_minor': payment['amount_minor'], 'currency': payment['currency']}
        except (KeyError, TypeError, ValueError, IndexError, AttributeError):
            raise PayPalError('invalid_paypal_capture') from None
