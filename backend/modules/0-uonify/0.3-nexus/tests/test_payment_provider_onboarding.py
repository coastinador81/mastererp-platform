import json
import sys
import unittest
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nexus_api.onboarding import OnboardingService
from nexus_api.handler import HttpError, _validated_secret
from nexus_api.stripe_adapter import StripeAdapter, StripeSettings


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


class Response:
    def __init__(self, value): self.value = value
    def __enter__(self): return self
    def __exit__(self, *_): return False
    def read(self): return json.dumps(self.value).encode()


class PaymentProviderOnboardingTests(unittest.TestCase):
    def test_new_account_does_not_require_oauth_client_id(self):
        value = _validated_secret({'secret_key': 'test', 'state_hmac_secret': 'x' * 64}, 'CREATE_NEW')
        self.assertEqual('test', value['secret_key'])

    def test_existing_account_requires_connect_client_id(self):
        with self.assertRaises(HttpError) as raised:
            _validated_secret({'secret_key': 'test', 'state_hmac_secret': 'x' * 64}, 'CONNECT_EXISTING')
        self.assertEqual(503, raised.exception.status)
        self.assertEqual('provider_configuration_required', raised.exception.code)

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


if __name__ == '__main__':
    unittest.main()
