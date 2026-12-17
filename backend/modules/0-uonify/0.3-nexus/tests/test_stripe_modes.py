"""Environment isolation at the connector boundary, without Stripe/AWS calls."""
import hashlib
import hmac
import json
import os
from unittest import TestCase
from unittest.mock import Mock, patch

from nexus_api.handler import HttpError, _stripe_environment, _validated_secret, _webhook
from nexus_api.stripe_adapter import StripeError


class StripeModeTests(TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, {'NEXUS_STRIPE_MODE': 'test',
            'NEXUS_STRIPE_REDIRECT_URL': 'https://nexus.example.test/callback',
            'NEXUS_STRIPE_API_VERSION': '2026-11-18.endive'})
        self.env.start()
        self.addCleanup(self.env.stop)

    def secret(self, prefix='rk_test_', declared=None):
        value = {'secret_key': prefix + 'fixture', 'webhook_secret': 'whsec_fixture',
                 'state_hmac_secret': 'x' * 64, 'connect_client_id': 'ca_fixture'}
        if declared is not None:
            value['environment'] = declared
        return value

    def event(self, secret, *, live=False, event_type='checkout.session.completed'):
        raw = json.dumps({'id': 'evt_mode_fixture', 'type': event_type, 'created': 2000,
                         'livemode': live, 'account': 'acct_fixture', 'data': {'object': {
                             'id': 'cs_mode_fixture', 'payment_status': 'paid',
                             'amount_total': 125, 'currency': 'eur'}}})
        signature = hmac.new(secret['webhook_secret'].encode(), ('2000.' + raw).encode(), hashlib.sha256).hexdigest()
        return {'body': raw, 'headers': {'stripe-signature': 't=2000,v1=' + signature}}

    def process(self, secret, event, authority):
        with patch('nexus_api.handler._secret', return_value=secret), patch('nexus_api.webhook.time.time', return_value=2000):
            return _webhook(event, authority)

    def test_default_without_mode_variable_stays_test_for_both_key_types(self):
        os.environ.pop('NEXUS_STRIPE_MODE')
        for prefix in ('sk_test_', 'rk_test_'):
            for operation in ('CREATE_NEW', 'CONNECT_EXISTING', 'CHECKOUT', 'WEBHOOK'):
                with self.subTest(prefix=prefix, operation=operation):
                    secret = self.secret(prefix)
                    self.assertEqual(_validated_secret(secret, operation), secret)
        with self.assertRaises(HttpError):
            _validated_secret(self.secret('rk_live_', 'live'), 'CHECKOUT')

    def test_live_requires_both_deployment_opt_in_and_explicit_secret_environment(self):
        os.environ['NEXUS_STRIPE_MODE'] = 'live'
        for prefix in ('sk_live_', 'rk_live_'):
            for operation in ('CREATE_NEW', 'CONNECT_EXISTING', 'CHECKOUT', 'WEBHOOK'):
                with self.subTest(prefix=prefix, operation=operation):
                    self.assertEqual(_stripe_environment(_validated_secret(self.secret(prefix, 'live'), operation)), 'live')
            with self.assertRaises(HttpError):
                _validated_secret(self.secret(prefix), 'CHECKOUT')

    def test_invalid_key_prefix_declaration_and_mode_never_validate(self):
        for mode, prefix, declared in [('live', 'rk_test_', 'live'), ('test', 'rk_live_', 'test'),
                ('test', 'pk_test_', 'test'), ('test', 'sk_org_live_', 'test'),
                ('production', 'rk_live_', 'live'), ('test', 'rk_test_', 'sandbox')]:
            with self.subTest(mode=mode, prefix=prefix):
                os.environ['NEXUS_STRIPE_MODE'] = mode
                with self.assertRaises(HttpError) as raised:
                    _validated_secret(self.secret(prefix, declared), 'CHECKOUT')
                self.assertEqual(raised.exception.status, 503)
                self.assertEqual(raised.exception.code, 'provider_configuration_required')
                self.assertNotIn('fixture', str(raised.exception))

    def test_checkout_webhooks_accept_each_matching_environment_and_key_type(self):
        for mode in ('test', 'live'):
            os.environ['NEXUS_STRIPE_MODE'] = mode
            for kind in ('sk', 'rk'):
                secret = self.secret(f'{kind}_{mode}_', mode)
                authority = Mock()
                authority.checkout_webhook.return_value = {'accepted': True}
                self.assertEqual(self.process(secret, self.event(secret, live=mode == 'live'), authority), {'accepted': True})
                authority.checkout_webhook.assert_called_once()
                self.assertIs(authority.checkout_webhook.call_args.args[0]['livemode'], mode == 'live')
                authority.webhook.assert_not_called()

    def test_opposite_mode_webhooks_never_reach_either_authority_command(self):
        for mode in ('test', 'live'):
            os.environ['NEXUS_STRIPE_MODE'] = mode
            secret = self.secret(f'rk_{mode}_', mode)
            for event_type in ('checkout.session.completed', 'account.updated'):
                authority = Mock()
                with self.assertRaises(HttpError) as raised:
                    self.process(secret, self.event(secret, live=mode != 'live', event_type=event_type), authority)
                self.assertEqual(raised.exception.status, 400)
                self.assertFalse(authority.mock_calls)

    def test_account_webhook_uses_the_same_environment_gate(self):
        os.environ['NEXUS_STRIPE_MODE'] = 'live'
        secret = self.secret('rk_live_', 'live')
        authority = Mock()
        with patch('nexus_api.handler.StripeAdapter') as adapter:
            adapter.return_value.account_status.return_value = {'charges_enabled': True}
            self.process(secret, self.event(secret, live=True, event_type='account.updated'), authority)
            adapter.return_value.account_status.assert_called_once_with('acct_fixture')
        authority.webhook.assert_called_once()
        authority.checkout_webhook.assert_not_called()

    def test_livemode_must_be_an_explicit_boolean_even_with_valid_signature(self):
        secret = self.secret()
        for value in (None, 'false', 'true', 0, 1):
            authority = Mock()
            with self.assertRaises(StripeError) as raised:
                self.process(secret, self.event(secret, live=value), authority)
            self.assertEqual(raised.exception.code, 'invalid_webhook_event')
            self.assertFalse(authority.mock_calls)
        event = self.event(secret)
        raw = json.loads(event['body'])
        raw.pop('livemode')
        event['body'] = json.dumps(raw)
        signature = hmac.new(secret['webhook_secret'].encode(), ('2000.' + event['body']).encode(), hashlib.sha256).hexdigest()
        event['headers']['stripe-signature'] = 't=2000,v1=' + signature
        with self.assertRaises(StripeError):
            self.process(secret, event, Mock())

    def test_invalid_signature_and_replaced_dev_key_never_write(self):
        secret, authority = self.secret(), Mock()
        event = self.event(secret)
        event['headers']['stripe-signature'] = 't=2000,v1=wrong'
        with self.assertRaises(StripeError):
            self.process(secret, event, authority)
        with self.assertRaises(HttpError) as raised:
            live = self.secret('rk_live_', 'live')
            self.process(live, self.event(live, live=True), authority)
        self.assertEqual(raised.exception.status, 503)
        self.assertFalse(authority.mock_calls)

    def test_http_checkout_rejects_replaced_dev_key_before_any_provider_or_authority_write(self):
        from nexus_api.handler import lambda_handler
        secret = self.secret('rk_live_', 'live')
        os.environ.update(NEXUS_AUTHORITY_FUNCTION='authority-test', NEXUS_STRIPE_SECRET_ARN='fixture-secret')
        event = {'requestContext': {'http': {'method': 'POST', 'path': '/v1/storefront/payments/stripe/sessions'},
            'authorizer': {'jwt': {'claims': {'iss': 'https://issuer.example.test', 'sub': 'fixture-user'}}}},
            'headers': {'x-tenant-id': '00000000-0000-0000-0000-000000000001', 'idempotency-key': 'checkout-fixture'},
            'body': json.dumps({'schema_version': 'stripe-checkout-session-v1', 'domain': 'shop.example.test',
                                'order_id': '00000000-0000-0000-0000-000000000002'})}
        with patch('boto3.client') as aws, patch('nexus_api.handler.AuthorityClient') as authority, \
                patch('nexus_api.handler.StripeAdapter') as adapter:
            aws.return_value.get_secret_value.return_value = {'SecretString': json.dumps(secret)}
            response = lambda_handler(event, None)
            self.assertEqual(response['statusCode'], 503)
            self.assertEqual(json.loads(response['body'])['error']['code'], 'provider_configuration_required')
            self.assertFalse(authority.return_value.mock_calls)
            adapter.assert_not_called()
            self.assertNotIn(secret['secret_key'], response['body'])

    def test_http_live_webhook_uses_validated_secrets_manager_configuration(self):
        from nexus_api.handler import lambda_handler
        os.environ.update(NEXUS_STRIPE_MODE='live', NEXUS_AUTHORITY_FUNCTION='authority-live',
                          NEXUS_STRIPE_SECRET_ARN='fixture-live-secret')
        secret = self.secret('rk_live_', 'live')
        event = self.event(secret, live=True)
        event['requestContext'] = {'http': {'method': 'POST', 'path': '/v1/nexus/webhooks/stripe'}}
        with patch('boto3.client') as aws, patch('nexus_api.handler.AuthorityClient') as authority, \
                patch('nexus_api.webhook.time.time', return_value=2000):
            aws.return_value.get_secret_value.return_value = {'SecretString': json.dumps(secret)}
            authority.return_value.checkout_webhook.return_value = {'accepted': True}
            response = lambda_handler(event, None)
            self.assertEqual(response['statusCode'], 200)
            self.assertEqual(json.loads(response['body']), {'accepted': True})
            self.assertIs(authority.return_value.checkout_webhook.call_args.args[0]['livemode'], True)
            aws.return_value.get_secret_value.assert_called_once_with(SecretId='fixture-live-secret')
