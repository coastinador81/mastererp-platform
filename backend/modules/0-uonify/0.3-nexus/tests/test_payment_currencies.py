import unittest
import hashlib
import hmac
import json
from nexus_api.webhook import verified_stripe_event
from nexus_api.completion import CompletionService
from test_payment_provider_onboarding import CompletionRepository, CompletionStripe
from urllib.parse import parse_qs

from nexus_api.stripe_adapter import StripeAdapter, StripeSettings, StripeError
from nexus_api.paypal_adapter import PayPalAdapter
from nexus_api.provider_eligibility import paypal_currencies
from test_payment_provider_onboarding import Response


class PaymentCurrencyTests(unittest.TestCase):
    def stripe(self, country='US', supported=None, charges=True):
        requests = []
        def opener(request, timeout):
            requests.append(request)
            if '/v1/accounts/' in request.full_url:
                return Response({'id': 'acct_test', 'country': country, 'charges_enabled': charges})
            if '/country_specs/' in request.full_url:
                return Response({'id': country, 'supported_payment_currencies': supported or ['usd', 'jpy', 'mxn']})
            return Response({'id': 'cs_test', 'url': 'https://checkout.stripe.com/c/test'})
        return StripeAdapter(StripeSettings('fixture', '', '', 'fixture'), opener), requests

    def payment(self, currency='usd', country='US'):
        return {'country_code': country, 'currency': currency, 'amount_minor': 1299,
                'payment_methods': ['card', 'mb_way'], 'attempt_id': 'test',
                'order_id': 'test', 'order_number': 'TEST'}

    def test_non_euro_charges_preserve_authoritative_amount_and_currency(self):
        for currency, country in [('usd', 'US'), ('mxn', 'MX'), ('jpy', 'JP')]:
            with self.subTest(currency=currency):
                stripe, requests = self.stripe(country=country)
                stripe.create_checkout_session('acct_test', self.payment(currency, country), '', '', 'key')
                payload = parse_qs(requests[-1].data.decode())
                self.assertEqual([currency], payload['line_items[0][price_data][currency]'])
                self.assertEqual(['1299'], payload['line_items[0][price_data][unit_amount]'])
                self.assertEqual('acct_test', requests[-1].headers['Stripe-account'])

    def test_rejects_wrong_legal_country_before_creating_session(self):
        stripe, requests = self.stripe(country='MX')
        with self.assertRaisesRegex(StripeError, 'provider_country_mismatch'):
            stripe.create_checkout_session('acct_test', self.payment(), '', '', 'key')
        self.assertFalse(any(request.data for request in requests))

    def test_rejects_unsupported_currency_or_disabled_account(self):
        for currency, charges in [('ves', True), ('usd', False)]:
            stripe, requests = self.stripe(charges=charges)
            with self.assertRaises(StripeError):
                stripe.create_checkout_session('acct_test', self.payment(currency), '', '', 'key')
            self.assertFalse(any(request.data for request in requests))

    def test_paypal_denominations_and_exact_provider_evidence(self):
        for currency in ['JPY', 'HUF', 'TWD', 'USD', 'MXN', 'GBP']:
            payment = {'currency': currency, 'amount_minor': 1299}
            amount = PayPalAdapter._amount(payment)
            self.assertEqual('1299' if currency in ['JPY', 'HUF', 'TWD'] else '12.99', amount['value'])
            PayPalAdapter._match_amount(amount, payment)
            with self.assertRaises(ValueError):
                PayPalAdapter._match_amount({'currency_code': currency, 'value': '129900'}, payment)
        with self.assertRaises(ValueError):
            PayPalAdapter._match_amount({'currency_code': 'JPY', 'value': '12.99'},
                                       {'currency': 'JPY', 'amount_minor': 1299})

    def test_paypal_domestic_currency_policy(self):
        self.assertIn('BRL', paypal_currencies('BR'))
        self.assertNotIn('BRL', paypal_currencies('US'))
        self.assertIn('MYR', paypal_currencies('MY'))
        self.assertNotIn('MYR', paypal_currencies('PT'))
        self.assertIn('GBP', paypal_currencies('GB'))

    def test_signed_non_euro_webhook_preserves_evidence_for_sql_matching(self):
        for currency in ['usd', 'jpy', 'mxn']:
            body = json.dumps({'id': 'evt_currency_fixture', 'type': 'checkout.session.completed',
                'created': 2000, 'livemode': False, 'account': 'acct_test',
                'data': {'object': {'id': 'cs_test', 'payment_status': 'paid',
                                   'amount_total': 1299, 'currency': currency}}})
            signature = hmac.new(b'fixture', f'2000.{body}'.encode(), hashlib.sha256).hexdigest()
            result = verified_stripe_event(body, f't=2000,v1={signature}', 'fixture', now=2000)
            self.assertEqual(currency, result['currency'])
            self.assertEqual(1299, result['amount_total'])

    def test_onboarding_rejects_different_legal_country(self):
        class WrongCountry(CompletionStripe):
            def account_status(self, account):
                return {**super().account_status(account), 'country_code': 'US'}
        repository = CompletionRepository()
        with self.assertRaisesRegex(StripeError, 'provider_country_mismatch'):
            CompletionService(repository, WrongCountry()).complete({}, 'company', 'state', '', 'key')
        self.assertIsNone(repository.completed)
