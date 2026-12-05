import base64
import copy
import json
import sys
import unittest
from io import BytesIO
from pathlib import Path
from urllib.error import HTTPError
from uuid import UUID

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nexus_api.paypal_adapter import PayPalAdapter
from nexus_api.paypal_client import PayPalClient, PayPalError, PayPalSettings, _NoRedirect
from nexus_api.paypal_webhook import verified_paypal_event


def payment():
    return {**{key: str(UUID(int=index)) for index, key in enumerate(
        ('tenant_id', 'company_id', 'store_id', 'order_id', 'attempt_id'), start=1)},
        'provider_account_ref': 'MERCHANT12345', 'amount_minor': 1299,
        'currency': 'EUR', 'domain': 'shop.test'}


def settings():
    return PayPalSettings('platform-client', 'private-secret', 'PARTNER12345', 'BN_TEST', 'WH_TEST')


def order(status='PAYER_ACTION_REQUIRED', capture_status=None):
    p = payment()
    unit = {'reference_id': p['attempt_id'], 'custom_id': p['order_id'],
            'amount': {'value': '12.99', 'currency_code': 'EUR'},
            'payee': {'merchant_id': p['provider_account_ref']}}
    if capture_status:
        unit['payments'] = {'captures': [{'id': 'CAPTURE12345', 'status': capture_status,
            'amount': {'value': '12.99', 'currency_code': 'EUR'}, 'final_capture': True,
            'seller_receivable_breakdown': {'sensitive': 'must-not-leak'}}]}
    return {'id': 'ORDER12345', 'intent': 'CAPTURE', 'status': status, 'purchase_units': [unit],
            'links': [{'rel': 'payer-action', 'href': 'https://www.sandbox.paypal.com/checkoutnow?token=ORDER12345'}],
            'payer': {'email_address': 'private@example.test'}}


class Client:
    def __init__(self, *responses):
        self.settings = settings()
        self.responses = list(responses)
        self.calls = []

    def request(self, method, path, payload=None, **kwargs):
        self.calls.append((method, path, payload, kwargs))
        return self.responses.pop(0)


class PayPalAdapterTests(unittest.TestCase):
    def test_create_uses_authority_amount_payee_and_capture_intent(self):
        client = Client(order())
        result = PayPalAdapter(client).initiate(payment(), 'https://shop.test/result',
                                               'https://shop.test/cancel', 'browser-key')
        method, path, body, headers = client.calls[0]
        self.assertEqual(('POST', '/v2/checkout/orders'), (method, path))
        self.assertEqual('CAPTURE', body['intent'])
        self.assertEqual({'currency_code': 'EUR', 'value': '12.99'}, body['purchase_units'][0]['amount'])
        self.assertEqual('MERCHANT12345', body['purchase_units'][0]['payee']['merchant_id'])
        self.assertEqual('MERCHANT12345', headers['merchant_id'])
        self.assertEqual('paypal', result.provider_code)
        self.assertNotIn('private', repr(result))

    def test_request_id_is_stable_and_scoped_to_every_boundary_and_operation(self):
        original = PayPalAdapter.request_id(payment(), 'create')
        self.assertEqual(36, len(original))
        for field in ('tenant_id', 'company_id', 'store_id', 'order_id', 'attempt_id'):
            changed = {**payment(), field: str(UUID(int=100))}
            self.assertNotEqual(original, PayPalAdapter.request_id(changed, 'create'), field)
        self.assertNotEqual(original, PayPalAdapter.request_id(payment(), 'capture'))
        client = Client(order(), order())
        adapter = PayPalAdapter(client)
        for key in ('browser-key-one', 'browser-key-two'):
            adapter.initiate(payment(), 'https://shop.test/result', 'https://shop.test/cancel', key)
        self.assertEqual(client.calls[0][3]['request_id'], client.calls[1][3]['request_id'])

    def test_invalid_amount_currency_or_scope_never_calls_paypal(self):
        for key, value in (('amount_minor', True), ('amount_minor', 0), ('amount_minor', 12.99),
                           ('amount_minor', -1), ('currency', 'VES'), ('tenant_id', 'bad'),
                           ('provider_account_ref', '../../other')):
            with self.subTest(key=key, value=value):
                client = Client()
                with self.assertRaises(PayPalError):
                    PayPalAdapter(client).initiate({**payment(), key: value},
                        'https://shop.test/result', 'https://shop.test/cancel', 'key')
                self.assertEqual([], client.calls)

    def test_return_urls_stay_on_canonical_store_domain(self):
        for url in ('http://shop.test/result', 'https://shop.test.attacker.test/result',
                    'https://shop.test@attacker.test/result', 'https://shop.test:444/result',
                    'https://shop.test/result\nInjected', '//shop.test/result'):
            client = Client()
            with self.assertRaises(PayPalError):
                PayPalAdapter(client).initiate(payment(), url, 'https://shop.test/cancel', 'key')
            self.assertEqual([], client.calls)

    def test_approval_url_is_exact_sandbox_host(self):
        for url in ('https://www.paypal.com/checkoutnow', 'https://www.sandbox.paypal.com.evil.test/',
                    'https://www.sandbox.paypal.com@evil.test/', 'javascript:alert(1)'):
            value = order()
            value['links'][0]['href'] = url
            with self.assertRaises(PayPalError):
                PayPalAdapter(Client(value)).initiate(payment(), 'https://shop.test/result',
                                                       'https://shop.test/cancel', 'key')

    def test_capture_reconciles_approved_order_and_returns_sanitized_result(self):
        for provider_status, expected in (('COMPLETED', 'PAID'), ('PENDING', 'PROCESSING'),
                                          ('DECLINED', 'FAILED'), ('DENIED', 'FAILED')):
            client = Client(order('APPROVED'), order('COMPLETED', provider_status))
            result = PayPalAdapter(client).capture(payment(), 'ORDER12345')
            self.assertEqual(expected, result['status'])
            self.assertEqual(provider_status, result['provider_status'])
            self.assertEqual(['GET', 'POST'], [call[0] for call in client.calls])
            self.assertNotIn('private', json.dumps(result))
            self.assertNotIn('sensitive', json.dumps(result))

    def test_already_captured_order_is_not_captured_again(self):
        client = Client(order('COMPLETED', 'COMPLETED'))
        self.assertEqual('PAID', PayPalAdapter(client).capture(payment(), 'ORDER12345')['status'])
        self.assertEqual(1, len(client.calls))

    def test_unapproved_order_never_captures(self):
        for status in ('CREATED', 'PAYER_ACTION_REQUIRED', 'VOIDED'):
            client = Client(order(status))
            with self.assertRaises(PayPalError):
                PayPalAdapter(client).capture(payment(), 'ORDER12345')
            self.assertEqual(1, len(client.calls))

    def test_mismatched_order_is_rejected_before_capture(self):
        for field, bad in (('payee', {'merchant_id': 'OTHER12345'}),
                           ('custom_id', str(UUID(int=100))), ('reference_id', str(UUID(int=101))),
                           ('amount', {'value': '13.00', 'currency_code': 'EUR'}),
                           ('amount', {'value': '12.99', 'currency_code': 'USD'}),
                           ('amount', {'value': 'NaN', 'currency_code': 'EUR'})):
            value = order('APPROVED')
            value['purchase_units'][0][field] = bad
            client = Client(value)
            with self.assertRaises(PayPalError):
                PayPalAdapter(client).capture(payment(), 'ORDER12345')
            self.assertEqual(1, len(client.calls))

    def test_malformed_or_partial_capture_never_confirms_paid(self):
        variants = []
        value = order('COMPLETED', 'COMPLETED')
        for field, bad in (('final_capture', False), ('status', 'REFUNDED'),
                           ('amount', {'value': '1.00', 'currency_code': 'EUR'})):
            changed = copy.deepcopy(value)
            changed['purchase_units'][0]['payments']['captures'][0][field] = bad
            variants.append(changed)
        variants.append(order('COMPLETED'))
        for response in variants:
            with self.assertRaises(PayPalError):
                PayPalAdapter(Client(response)).capture(payment(), 'ORDER12345')


class PayPalTransportTests(unittest.TestCase):
    def test_oauth_platform_credentials_and_seller_assertion(self):
        requests = []
        def opener(request, timeout):
            requests.append(request)
            self.assertEqual(5, timeout)
            return BytesIO(json.dumps({'access_token': 'server-token', 'token_type': 'Bearer'}
                if len(requests) == 1 else {'id': 'ORDER12345'}).encode())
        client = PayPalClient(settings(), opener)
        client.request('POST', '/v2/checkout/orders', {}, merchant_id='MERCHANT12345', request_id='request-123')
        self.assertEqual('https://api-m.sandbox.paypal.com/v1/oauth2/token', requests[0].full_url)
        headers = requests[1].headers
        self.assertEqual('Bearer server-token', headers['Authorization'])
        assertion = headers['Paypal-auth-assertion'].split('.')
        claims = json.loads(base64.urlsafe_b64decode(assertion[1] + '=' * (-len(assertion[1]) % 4)))
        self.assertEqual({'iss': 'platform-client', 'payer_id': 'MERCHANT12345'}, claims)
        self.assertEqual('request-123', headers['Paypal-request-id'])
        self.assertNotIn('private-secret', repr(settings()))
        self.assertIsNone(_NoRedirect().redirect_request(None, None, 302, '', {}, 'https://evil.test'))

    def test_live_configuration_fails_closed(self):
        with self.assertRaisesRegex(PayPalError, 'paypal_live_not_enabled'):
            PayPalSettings('client', 'secret', 'PARTNER12345', 'BN', 'WH', 'live')

    def test_provider_error_bodies_are_never_exposed(self):
        def opener(request, timeout):
            raise HTTPError(request.full_url, 422, 'private-secret', {}, BytesIO(b'private-secret'))
        with self.assertRaises(PayPalError) as raised:
            PayPalClient(settings(), opener).request('POST', '/v2/checkout/orders', {})
        self.assertEqual('provider_request_rejected', str(raised.exception))
        self.assertTrue(raised.exception.__suppress_context__)

    def test_no_arbitrary_url_or_path_reaches_transport(self):
        def opener(*args, **kwargs):
            self.fail('transport must not be called')
        for path in ('https://evil.test/', '//evil.test/', '/v2/../secrets', '/v2/orders?secret=1'):
            with self.assertRaises(PayPalError):
                PayPalClient(settings(), opener).request('GET', path)


class PayPalWebhookTests(unittest.TestCase):
    def headers(self):
        return {'PAYPAL-AUTH-ALGO': 'SHA256withRSA',
                'PAYPAL-CERT-URL': 'https://api.sandbox.paypal.com/v1/notifications/certs/CERT-123',
                'PAYPAL-TRANSMISSION-ID': 'delivery-123', 'PAYPAL-TRANSMISSION-SIG': 'signature',
                'PAYPAL-TRANSMISSION-TIME': '2026-12-04T12:00:00Z'}

    def body(self):
        return json.dumps({'id': 'event-123', 'event_type': 'PAYMENT.CAPTURE.COMPLETED',
                           'resource': {'id': 'CAPTURE12345'}})

    def test_only_successful_official_verification_returns_event(self):
        client = Client({'verification_status': 'SUCCESS'})
        result = verified_paypal_event(self.body(), self.headers(), client)
        self.assertEqual('event-123', result['id'])
        self.assertEqual('/v1/notifications/verify-webhook-signature', client.calls[0][1])
        self.assertEqual('WH_TEST', client.calls[0][2]['webhook_id'])
        self.assertEqual(json.loads(self.body()), client.calls[0][2]['webhook_event'])
        for response in ({'verification_status': 'FAILURE'}, {}, {'verification_status': True}):
            with self.assertRaises(PayPalError):
                verified_paypal_event(self.body(), self.headers(), Client(response))

    def test_missing_headers_and_untrusted_certificate_fail_before_request(self):
        for headers in ({}, {**self.headers(), 'PAYPAL-CERT-URL': 'http://169.254.169.254/'}):
            client = Client()
            with self.assertRaises(PayPalError):
                verified_paypal_event(self.body(), headers, client)
            self.assertEqual([], client.calls)

    def test_altered_event_is_sent_to_verifier_and_failure_rejected(self):
        client = Client({'verification_status': 'FAILURE'})
        altered = self.body().replace('CAPTURE12345', 'OTHER12345')
        with self.assertRaises(PayPalError):
            verified_paypal_event(altered, self.headers(), client)
        self.assertEqual('OTHER12345', client.calls[0][2]['webhook_event']['resource']['id'])

    def test_malformed_body_fails_before_request(self):
        for body in ('{', '[]', '{}', 'x' * 131073,
                     '{"id":"one","id":"two","event_type":"x","resource":{}}'):
            client = Client()
            with self.assertRaises(PayPalError):
                verified_paypal_event(body, self.headers(), client)
            self.assertEqual([], client.calls)

    def test_conflicting_case_insensitive_headers_are_rejected(self):
        client = Client()
        with self.assertRaises(PayPalError):
            verified_paypal_event(self.body(), {**self.headers(), 'paypal-auth-algo': 'other'}, client)
        self.assertEqual([], client.calls)


if __name__ == '__main__':
    unittest.main()
