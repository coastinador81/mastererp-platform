import copy
import unittest
from types import SimpleNamespace
from unittest.mock import Mock
from nexus_api.paypal_client import PayPalError
from nexus_api.paypal_onboarding import PayPalOnboarding, merchant_capabilities, PAYMENT_SCOPE, REFUND_SCOPE
from nexus_api.provider_eligibility import provider_eligibility
from nexus_api.paypal_repository import operation


class PayPalOnboardingTests(unittest.TestCase):
    def setUp(self):
        self.evidence = {'country': 'ES', 'merchant_id': 'SELLER123', 'tracking_id': 'tracking',
            'payments_receivable': True, 'primary_email_confirmed': True,
            'products': [{'name': 'EXPRESS_CHECKOUT', 'status': 'ACTIVE'}],
            'oauth_integrations': [{'oauth_third_party': [{'partner_client_id': 'client',
                'scopes': [PAYMENT_SCOPE, REFUND_SCOPE]}]}]}
        self.authority, self.client = Mock(), Mock()
        self.client.settings = SimpleNamespace(partner_merchant_id='PARTNER123', client_id='client')
        self.service = PayPalOnboarding(self.authority, self.client, b'x'*32, 'https://nexus.example/')
        self.event = {'headers': {'x-tenant-id': 'tenant'}}
        self.authority.company.return_value = {'country_code': 'ES', 'currency_code': 'EUR'}
        self.authority.paypal.return_value = {'status': 'ACTION_REQUIRED', 'tracking_id': 'tracking',
            'connection_ref': 'safe-reference', 'version': 1, 'attempt_id': 'attempt'}
        self.client.request.return_value = {'links': [{'rel': 'action_url', 'href': 'https://www.sandbox.paypal.com/onboard'}]}

    def test_requires_explicit_share_data_consent(self):
        for consent in (False, None, 'true', 1):
            with self.assertRaises(PayPalError): self.service.start(self.event, 'company', 'key-12345', consent)
        self.authority.company.assert_not_called()

    def test_authorized_start_uses_server_company_and_tracking(self):
        result = self.service.start(self.event, 'company', 'key-12345', True)
        self.assertEqual(result['status'], 'ACTION_REQUIRED')
        request = self.client.request.call_args.args[2]
        self.assertEqual(request['legal_country_code'], 'ES')
        self.assertEqual(request['tracking_id'], 'tracking')
        self.assertTrue(request['legal_consents'][0]['granted'])
        self.assertNotIn('merchant_id', result)

    def test_base_currency_does_not_block_onboarding(self):
        self.authority.company.return_value = {'country_code': 'VE', 'currency_code': 'VES'}
        self.assertEqual(self.service.start(self.event, 'company', 'key-12345', True)['status'], 'ACTION_REQUIRED')

    def test_redirect_rejects_other_host_and_credentials(self):
        for url in ('https://evil.example/', 'http://www.sandbox.paypal.com/', 'https://user@www.sandbox.paypal.com/'):
            self.client.request.return_value = {'links': [{'rel': 'action_url', 'href': url}]}
            with self.assertRaises(PayPalError): self.service.start(self.event, 'company', 'key-12345', True)

    def test_merchant_and_tracking_must_match(self):
        for key in ('merchant_id', 'tracking_id'):
            value = copy.deepcopy(self.evidence); value[key] = 'wrong'
            with self.assertRaises(PayPalError): merchant_capabilities(value, 'SELLER123', 'client', 'tracking')

    def test_only_platform_consent_counts(self):
        self.assertTrue(merchant_capabilities(self.evidence, 'SELLER123', 'client', 'tracking')['ready'])
        self.assertFalse(merchant_capabilities(self.evidence, 'SELLER123', 'other', 'tracking')['ready'])
        self.evidence['primary_email_confirmed'] = False
        self.assertFalse(merchant_capabilities(self.evidence, 'SELLER123', 'client', 'tracking')['ready'])

    def test_malformed_scopes_fail_closed(self):
        self.evidence['oauth_integrations'][0]['oauth_third_party'][0]['scopes'] = PAYMENT_SCOPE
        with self.assertRaises(PayPalError): merchant_capabilities(self.evidence, 'SELLER123', 'client', 'tracking')

    def test_country_policy_is_reusable_and_excludes_send_only(self):
        for country in ('PT', 'VE', 'ES', 'US', 'CA', 'MX', 'JP'):
            self.assertTrue(provider_eligibility({'country_code': country, 'currency_code': 'USD'})['providers'][1]['eligible'])
        for country in ('NG', 'BO', 'ZZ'):
            self.assertFalse(provider_eligibility({'country_code': country, 'currency_code': 'USD'})['providers'][1]['eligible'])

    def test_authority_commands_are_explicit(self):
        self.assertEqual(operation('paypal_payment_status'), 'integrations.paypal.payment.status')
        with self.assertRaises(ValueError): operation('paypal_event_delete')

    def test_verify_uses_tracking_lookup_not_browser_merchant(self):
        self.client.request.side_effect = [{'merchant_id': 'SELLER123'}, self.evidence]
        self.service.verify(self.event, 'company', 'a'*64)
        self.assertEqual(self.client.request.call_args_list[0].kwargs['query'], {'tracking_id': 'tracking'})
        complete = self.authority.paypal.call_args_list[-2]
        self.assertTrue(complete.kwargs['ready'])

if __name__ == '__main__': unittest.main()
