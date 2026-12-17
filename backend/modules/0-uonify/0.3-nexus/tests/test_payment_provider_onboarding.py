import json
import hashlib
import hmac
import sys
import unittest
from io import BytesIO
from datetime import datetime
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nexus_api.onboarding import OnboardingService
from nexus_api.authority_handler import _operation
from nexus_api.completion import CompletionService
from nexus_api.checkout import CheckoutService
from nexus_api.handler import HttpError, _disconnect, _validated_secret, _webhook_secrets
from nexus_api.stripe_adapter import StripeAdapter, StripeError, StripeSettings
from nexus_api.webhook import verified_stripe_event


class Repository:
    def __init__(self):
        self.states = []

    def start(self, event, company, provider, mode, state_hash, expires, key):
        self.states.append(state_hash)
        return {'attempt_id': 'attempt-1', 'connection_ref': 'connection.stripe.attempt-1', 'version': 1}

    def company(self, event, company):
        return {'legal_name': 'Loja Portugal', 'country_code': 'PT', 'currency_code': 'EUR'}

    def mark_action(self, event, company, attempt, version, account):
        return {'connection_ref': 'connection.stripe.attempt-1', 'version': 2}


class Stripe:
    def __init__(self):
        self.states = []

    def start(self, mode, state, company, key):
        self.states.append(state)
        return {'url': 'https://connect.stripe.test/action', 'account_ref': None}


class CompletionRepository:
    def company(self, event, company):
        return {'country_code': 'PT'}
    def __init__(self, mode='CREATE_NEW'):
        self.mode = mode; self.completed = None
    def resolve(self, event, company, state_hash):
        return {'setup_mode': self.mode, 'status': 'ACTION_REQUIRED',
                'provider_account_ref': 'acct_portugal'}
    def complete(self, event, company, state_hash, status):
        self.completed = status
        return {'connection_ref': 'connection.stripe.fixture', 'provider_code': 'stripe',
                'status': 'CONNECTED', **status, 'version': 3}


class CompletionStripe:
    def exchange_code(self, code): return 'acct_existing'
    def account_status(self, account):
        return {'account_ref': account, 'country_code': 'PT', 'charges_enabled': True, 'payouts_enabled': True,
                'details_submitted': True, 'requirements_due_count': 0}


class Response:
    def __init__(self, value): self.value = value
    def __enter__(self): return self
    def __exit__(self, *_): return False
    def read(self): return json.dumps(self.value).encode()


class PaymentProviderOnboardingTests(unittest.TestCase):
    def test_completion_commands_share_the_authorized_database_operation(self):
        self.assertEqual('integrations.provider_onboarding.complete', _operation('resolve'))
        self.assertEqual('integrations.provider_onboarding.complete', _operation('complete'))
        self.assertEqual('integrations.provider_connection.read', _operation('connection'))
        self.assertEqual('integrations.provider_connection.resume', _operation('resume'))
        self.assertEqual('integrations.provider_connection.disconnect', _operation('disconnect_context'))
        self.assertEqual('integrations.provider_connection.disconnect', _operation('disconnect'))
        self.assertEqual('integrations.payment.checkout.start', _operation('checkout_start'))
        self.assertEqual('integrations.payment.checkout.attach', _operation('checkout_attach'))
        self.assertEqual('integrations.payment.checkout.webhook', _operation('checkout_webhook'))

    def test_checkout_secret_only_requires_server_key(self):
        self.assertEqual('sk_test_fixture', _validated_secret({'secret_key': 'sk_test_fixture'}, 'CHECKOUT')['secret_key'])

    def test_checkout_session_is_a_direct_connected_account_charge(self):
        requests = []
        def opener(request, timeout):
            requests.append(request)
            if '/v1/accounts/' in request.full_url:
                return Response({'id': 'acct_portugal', 'country': 'PT', 'charges_enabled': True})
            if '/country_specs/' in request.full_url:
                return Response({'id': 'PT', 'supported_payment_currencies': ['eur', 'usd']})
            return Response({'id': 'cs_test_fixture', 'url': 'https://checkout.stripe.com/c/pay/test'})
        adapter = StripeAdapter(StripeSettings('sk_test_fixture', '', 'https://nexus.test/callback',
                                               '2026-11-18.endive'), opener)
        result = adapter.create_checkout_session('acct_portugal', {
            'attempt_id': '00000000-0000-0000-0000-000000000001',
            'order_id': '00000000-0000-0000-0000-000000000002', 'order_number': 'ORD-TEST',
            'amount_minor': 1299, 'currency': 'eur', 'country_code': 'PT', 'payment_methods': ['card', 'link'],
        }, 'https://shop.test/success', 'https://shop.test/cancel', 'request-123')
        payload = parse_qs(requests[-1].data.decode())
        self.assertEqual('acct_portugal', requests[-1].headers['Stripe-account'])
        self.assertEqual(['1299'], payload['line_items[0][price_data][unit_amount]'])
        self.assertEqual(['card'], payload['allowed_payment_method_types[0]'])
        self.assertEqual(['link'], payload['allowed_payment_method_types[1]'])
        self.assertFalse(any(key.startswith('payment_method_types[') for key in payload))
        self.assertEqual('cs_test_fixture', result['session_id'])

    def test_payment_methods_come_from_connected_account_default_configuration(self):
        requests = []
        def opener(request, timeout):
            requests.append(request)
            return Response({'data': [{
                'id': 'pmc_connected', 'active': True, 'is_default': True,
                'card': {'available': True, 'display_preference': {'value': 'on'}},
                'link': {'available': True, 'display_preference': {'value': 'off'}},
                'mb_way': {'available': True, 'display_preference': {'value': 'on'}},
                'paypal': {'available': False, 'display_preference': {'value': 'on'}},
            }]})
        adapter = StripeAdapter(StripeSettings('sk_test_fixture', '', 'https://nexus.test/callback',
                                               '2026-11-18.endive'), opener)
        self.assertEqual([
            {'code': 'card', 'label': 'Tarjeta', 'settlement': 'synchronous'},
            {'code': 'mb_way', 'label': 'MB WAY', 'settlement': 'asynchronous'},
        ], adapter.payment_methods('acct_portugal'))
        self.assertEqual('acct_portugal', requests[0].headers['Stripe-account'])

    def test_checkout_service_attaches_session_before_returning_redirect(self):
        class Authority:
            def checkout_start(self, event, domain, order, key):
                return {'attempt_id': 'attempt-1', 'order_id': str(order), 'order_number': 'ORD-1',
                        'amount_minor': 1000, 'currency': 'eur', 'provider_account_ref': 'acct_pt',
                        'domain': 'salascorreia.pt', 'payment_methods': ['card']}
            def checkout_attach(self, event, attempt, session): self.attached = (attempt, session)
        class CheckoutStripe:
            def create_checkout_session(self, account, payment, success, cancel, key):
                self.urls = (success, cancel)
                self.idempotency_key = key
                return {'session_id': 'cs_test_1', 'url': 'https://checkout.stripe.com/c/pay/test'}
        authority, stripe = Authority(), CheckoutStripe()
        value = CheckoutService(authority, stripe).start({}, 'salascorreia.pt',
            '00000000-0000-0000-0000-000000000002', 'request-123')
        self.assertEqual(('attempt-1', 'cs_test_1'), authority.attached)
        self.assertIn('{CHECKOUT_SESSION_ID}', stripe.urls[0])
        self.assertEqual('request-123:allowed-methods-v1', stripe.idempotency_key)
        self.assertEqual('https://checkout.stripe.com/c/pay/test', value['checkout_url'])

    def test_resume_reuses_the_existing_account_and_rotates_state(self):
        class ResumeRepository(Repository):
            def resume(self, event, company, provider, state_hash, expires, key):
                self.states.append(state_hash)
                return {'connection_ref': 'connection.stripe.attempt-1', 'setup_mode': 'CREATE_NEW',
                        'provider_account_ref': 'acct_portugal', 'version': 3}
        class ResumeStripe(Stripe):
            def account_link(self, account, state, key):
                self.states.append(state); self.account = account
                return 'https://connect.stripe.test/resume'
        repository, stripe = ResumeRepository(), ResumeStripe()
        result = OnboardingService(repository, stripe, b'x' * 32).resume({}, 'company-1', 'request-123')
        self.assertEqual('acct_portugal', stripe.account)
        self.assertNotEqual(repository.states[0], stripe.states[0])
        self.assertEqual('ACTION_REQUIRED', result['status'])
        self.assertEqual('https://connect.stripe.test/resume', result['action']['url'])

    def test_unsupported_country_stops_before_attempt_or_provider_call(self):
        class VenezuelaRepository(Repository):
            def company(self, event, company):
                return {'legal_name': 'Empresa', 'country_code': 'VE', 'currency_code': 'VES'}
        repository, stripe = VenezuelaRepository(), Stripe()
        with self.assertRaises(StripeError) as raised:
            OnboardingService(repository, stripe, b'x' * 32).start(
                {}, 'company-1', 'CREATE_NEW', 'request-123')
        self.assertEqual('provider_country_unsupported', raised.exception.code)
        self.assertEqual([], repository.states)
        self.assertEqual([], stripe.states)

    def test_new_account_does_not_require_oauth_client_id(self):
        value = _validated_secret({'secret_key': 'sk_test_fixture', 'state_hmac_secret': 'x' * 64}, 'CREATE_NEW')
        self.assertEqual('sk_test_fixture', value['secret_key'])

    def test_existing_account_requires_connect_client_id(self):
        with self.assertRaises(HttpError) as raised:
            _validated_secret({'secret_key': 'sk_test_fixture', 'state_hmac_secret': 'x' * 64}, 'CONNECT_EXISTING')
        self.assertEqual(503, raised.exception.status)
        self.assertEqual('provider_configuration_required', raised.exception.code)

    def test_webhook_requires_its_signing_secret(self):
        with self.assertRaises(HttpError):
            _validated_secret({'secret_key': 'sk_test_fixture'}, 'WEBHOOK')

    def test_checkout_webhook_secret_is_optional_and_keeps_accounts_secret(self):
        self.assertEqual(('whsec_accounts',), _webhook_secrets({'webhook_secret': 'whsec_accounts'}))
        self.assertEqual(('whsec_accounts', 'whsec_checkout'), _webhook_secrets({
            'webhook_secret': 'whsec_accounts', 'checkout_webhook_secret': 'whsec_checkout'}))

    def test_invalid_optional_checkout_webhook_secret_fails_closed(self):
        with self.assertRaises(HttpError):
            _webhook_secrets({'webhook_secret': 'whsec_accounts', 'checkout_webhook_secret': ''})

    def test_state_is_deterministic_and_only_its_hash_reaches_repository(self):
        repository, stripe = Repository(), Stripe()
        service = OnboardingService(repository, stripe, b'x' * 32)
        first = service.start({}, 'company-1', 'CONNECT_EXISTING', 'request-123')
        service.start({}, 'company-1', 'CONNECT_EXISTING', 'request-123')
        self.assertEqual(stripe.states[0], stripe.states[1])
        self.assertNotEqual(repository.states[0], stripe.states[0])
        self.assertEqual(64, len(repository.states[0]))
        self.assertEqual('ACTION_REQUIRED', first['status'])
        self.assertIsInstance(datetime.fromisoformat(first['action']['expires_at']), datetime)

    def test_existing_account_uses_csrf_state_and_fixed_redirect(self):
        adapter = StripeAdapter(StripeSettings('secret', 'ca_test', 'https://nexus.test/callback',
                                               '2026-11-18.endive'))
        result = adapter.start('CONNECT_EXISTING', 'state-value', {}, 'request-123')
        query = parse_qs(urlparse(result['url']).query)
        self.assertEqual(['state-value'], query['state'])
        self.assertEqual(['https://nexus.test/callback'], query['redirect_uri'])
        self.assertNotIn('secret', result['url'])

    def test_existing_oauth_account_is_deauthorized_server_side(self):
        requests = []
        def opener(request, timeout):
            requests.append(request)
            return Response({'stripe_user_id': 'acct_existing'})
        adapter = StripeAdapter(StripeSettings('secret', 'ca_test', 'https://nexus.test/callback',
                                               '2026-11-18.endive'), opener)
        adapter.deauthorize('acct_existing')
        payload = parse_qs(requests[0].data.decode())
        self.assertEqual('https://connect.stripe.com/oauth/deauthorize', requests[0].full_url)
        self.assertEqual(['ca_test'], payload['client_id'])
        self.assertEqual(['acct_existing'], payload['stripe_user_id'])

    def test_platform_created_account_disconnects_without_deleting_stripe_account(self):
        class Authority:
            def disconnect_context(self, event, company, provider):
                return {'setup_mode': 'CREATE_NEW', 'status': 'CONNECTED',
                        'provider_account_ref': 'acct_portugal', 'version': 3}
            def disconnect(self, event, company, provider, version, key):
                self.command = (company, provider, version, key)
                return {'provider_code': 'stripe', 'status': 'DISCONNECTED', 'version': 4}
        authority = Authority()
        event = {'pathParameters': {'company_id': '8eea4288-9bfb-4968-87a4-b04ccc4203c4'},
                 'headers': {'idempotency-key': 'request-123'}, 'body': '{"version":3}'}
        result = _disconnect(event, authority)
        self.assertEqual('DISCONNECTED', result['status'])
        self.assertEqual(('8eea4288-9bfb-4968-87a4-b04ccc4203c4', 'STRIPE', 3, 'request-123'),
                         authority.command)

    def test_new_account_uses_accounts_v2_and_hosted_onboarding(self):
        requests = []
        def opener(request, timeout):
            requests.append(request)
            return Response({'id': 'acct_portugal'} if len(requests) == 1
                            else {'url': 'https://connect.stripe.test/onboarding'})
        adapter = StripeAdapter(StripeSettings('secret', 'ca_test', 'https://nexus.test/callback',
                                               '2026-11-18.endive'), opener)
        result = adapter.start('CREATE_NEW', 'safe-state',
                               {'legal_name': 'Loja', 'country_code': 'PT', 'currency_code': 'EUR'}, 'request-123')
        account_payload = json.loads(requests[0].data)
        self.assertEqual('pt', account_payload['identity']['country'])
        self.assertEqual('eur', account_payload['defaults']['currency'])
        self.assertEqual('acct_portugal', result['account_ref'])
        self.assertEqual('https://api.stripe.com/v2/core/accounts', requests[0].full_url)
        self.assertEqual('https://api.stripe.com/v1/account_links', requests[1].full_url)
        self.assertEqual('2026-11-18.endive', requests[0].headers['Stripe-version'])
        link_payload = parse_qs(requests[1].data.decode())
        self.assertEqual(['refresh'], parse_qs(urlparse(link_payload['refresh_url'][0]).query)['stripe_flow'])
        self.assertEqual(['return'], parse_qs(urlparse(link_payload['return_url'][0]).query)['stripe_flow'])

    def test_country_rejection_is_sanitized_for_the_company(self):
        def opener(request, timeout):
            raise HTTPError(request.full_url, 400, 'Bad Request', {}, BytesIO(json.dumps({
                'error': {
                    'code': 'country_unsupported',
                    'message': 'Provider diagnostic must not reach the client',
                    'param': 'identity.country',
                    'type': 'invalid_request_error',
                },
            }).encode()))
        adapter = StripeAdapter(StripeSettings('secret', 'ca_test', 'https://nexus.test/callback',
                                               '2026-11-18.endive'), opener)
        with self.assertRaises(StripeError) as raised:
            adapter.start('CREATE_NEW', 'safe-state',
                          {'legal_name': 'Empresa', 'country_code': 'VE', 'currency_code': 'VES'}, 'request-123')
        self.assertEqual('provider_country_unsupported', raised.exception.code)
        self.assertNotIn('Provider diagnostic', str(raised.exception))

    def test_other_provider_validation_error_is_sanitized(self):
        def opener(request, timeout):
            raise HTTPError(request.full_url, 400, 'Bad Request', {}, BytesIO(json.dumps({
                'error': {'code': 'parameter_invalid', 'message': 'Internal provider detail'},
            }).encode()))
        adapter = StripeAdapter(StripeSettings('secret', 'ca_test', 'https://nexus.test/callback',
                                               '2026-11-18.endive'), opener)
        with self.assertRaises(StripeError) as raised:
            adapter.start('CREATE_NEW', 'safe-state',
                          {'legal_name': 'Empresa', 'country_code': 'PT', 'currency_code': 'EUR'}, 'request-123')
        self.assertEqual('provider_request_rejected', raised.exception.code)
        self.assertNotIn('Internal provider detail', str(raised.exception))

    def test_authenticated_completion_never_persists_oauth_code(self):
        repository = CompletionRepository('CONNECT_EXISTING')
        result = CompletionService(repository, CompletionStripe()).complete(
            {}, 'company-1', 'a' * 64, 'ac_fixture_once', 'request-123')
        self.assertEqual('CONNECTED', result['status'])
        self.assertEqual('acct_existing', repository.completed['account_ref'])
        self.assertNotIn('ac_fixture_once', json.dumps(repository.completed))

    def test_signed_webhook_rejects_replay_window_and_accepts_valid_signature(self):
        body = json.dumps({'id': 'evt_fixture_123', 'type': 'account.updated', 'created': 1000,
                           'livemode': False, 'account': 'acct_fixture_123', 'data': {'object': {}}})
        signature = hmac.new(b'whsec_fixture', f'1000.{body}'.encode(), hashlib.sha256).hexdigest()
        event = verified_stripe_event(body, f't=1000,v1={signature}', 'whsec_fixture', now=1000)
        self.assertEqual('acct_fixture_123', event['account_ref'])
        self.assertEqual('1970-01-01T00:16:40+00:00', event['created_at'])
        with self.assertRaises(Exception):
            verified_stripe_event(body, f't=1000,v1={signature}', 'whsec_fixture', now=1400)

    def test_signed_accounts_v2_thin_event_uses_related_account(self):
        body = json.dumps({'id': 'evt_v2_fixture_123', 'object': 'v2.core.event',
                           'type': 'v2.core.account[requirements].updated',
                           'created': '2026-11-26T23:59:00Z', 'livemode': False,
                           'related_object': {'id': 'acct_portugal', 'type': 'v2.core.account',
                                              'url': '/v2/core/accounts/acct_portugal'}})
        signature = hmac.new(b'whsec_fixture', f'2000.{body}'.encode(), hashlib.sha256).hexdigest()
        event = verified_stripe_event(body, f't=2000,v1={signature}', 'whsec_fixture', now=2000)
        self.assertEqual('acct_portugal', event['account_ref'])
        self.assertEqual('2026-11-26T23:59:00+00:00', event['created_at'])

    def test_signed_checkout_event_requires_paid_amount_and_currency(self):
        body = json.dumps({'id': 'evt_checkout_fixture', 'type': 'checkout.session.completed',
                           'created': 2000, 'livemode': False, 'account': 'acct_portugal',
                           'data': {'object': {'id': 'cs_test_fixture', 'payment_status': 'paid',
                                              'amount_total': 1299, 'currency': 'eur'}}})
        signature = hmac.new(b'whsec_fixture', f'2000.{body}'.encode(), hashlib.sha256).hexdigest()
        event = verified_stripe_event(body, f't=2000,v1={signature}', 'whsec_fixture', now=2000)
        self.assertEqual('cs_test_fixture', event['session_id'])
        self.assertEqual(1299, event['amount_total'])

    def test_checkout_event_accepts_the_dedicated_signing_secret(self):
        body = json.dumps({'id': 'evt_checkout_dedicated', 'type': 'checkout.session.completed',
                           'created': 2000, 'livemode': False, 'account': 'acct_portugal',
                           'data': {'object': {'id': 'cs_test_dedicated', 'payment_status': 'paid',
                                              'amount_total': 293, 'currency': 'eur'}}})
        signature = hmac.new(b'whsec_checkout', f'2000.{body}'.encode(), hashlib.sha256).hexdigest()
        event = verified_stripe_event(body, f't=2000,v1={signature}',
                                      ('whsec_accounts', 'whsec_checkout'), now=2000)
        self.assertEqual('cs_test_dedicated', event['session_id'])

    def test_async_checkout_events_preserve_the_final_payment_state(self):
        for event_type, payment_status in (
                ('checkout.session.async_payment_succeeded', 'paid'),
                ('checkout.session.async_payment_failed', 'unpaid')):
            body = json.dumps({'id': f'evt_{payment_status}_fixture', 'type': event_type,
                               'created': 2000, 'livemode': False, 'account': 'acct_portugal',
                               'data': {'object': {'id': f'cs_{payment_status}_fixture',
                                                  'payment_status': payment_status,
                                                  'amount_total': 293, 'currency': 'eur'}}})
            signature = hmac.new(b'whsec_checkout', f'2000.{body}'.encode(), hashlib.sha256).hexdigest()
            event = verified_stripe_event(body, f't=2000,v1={signature}', 'whsec_checkout', now=2000)
            self.assertEqual(event_type, event['event_type'])
            self.assertEqual(payment_status, event['payment_status'])

    def test_accounts_v2_thin_event_rejects_wrong_related_object_type(self):
        body = json.dumps({'id': 'evt_v2_fixture_456', 'object': 'v2.core.event',
                           'type': 'v2.core.account.updated', 'created': 2000,
                           'livemode': False,
                           'related_object': {'id': 'acct_portugal', 'type': 'v2.core.customer'}})
        signature = hmac.new(b'whsec_fixture', f'2000.{body}'.encode(), hashlib.sha256).hexdigest()
        with self.assertRaises(Exception):
            verified_stripe_event(body, f't=2000,v1={signature}', 'whsec_fixture', now=2000)


if __name__ == '__main__':
    unittest.main()
