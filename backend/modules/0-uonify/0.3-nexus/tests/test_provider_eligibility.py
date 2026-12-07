import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nexus_api.provider_eligibility import (ProviderCountryUnsupported,
                                              provider_eligibility, require_provider)


class ProviderEligibilityTests(unittest.TestCase):
    def test_venezuela_offers_paypal_and_blocks_stripe(self):
        value = provider_eligibility({'country_code': 'VE', 'currency_code': 'VES'})
        providers = {item['provider_code']: item for item in value['providers']}
        self.assertFalse(providers['stripe']['eligible'])
        self.assertTrue(providers['paypal']['eligible'])
        with self.assertRaises(ProviderCountryUnsupported):
            require_provider({'country_code': 'VE', 'currency_code': 'VES'}, 'stripe')

    def test_portugal_offers_stripe_and_paypal(self):
        value = provider_eligibility({'country_code': 'PT', 'currency_code': 'EUR'})
        self.assertTrue(all(item['eligible'] for item in value['providers']))

    def test_unknown_country_fails_closed(self):
        value = provider_eligibility({'country_code': 'ZZ', 'currency_code': 'USD'})
        self.assertFalse(any(item['eligible'] for item in value['providers']))

    def test_invalid_company_jurisdiction_is_rejected(self):
        with self.assertRaises(ValueError):
            provider_eligibility({'country_code': '', 'currency_code': 'VES'})


if __name__ == '__main__':
    unittest.main()


class CheckoutCurrencyPolicyTests(unittest.TestCase):
    def test_country_eligibility_is_distinct_from_order_currency(self):
        result = provider_eligibility({'country_code': 'VE', 'currency_code': 'VES'})
        paypal = next(item for item in result['providers'] if item['provider_code'] == 'paypal')
        self.assertTrue(paypal['eligible'])
        self.assertIn('USD', paypal['checkout_currencies'])
        self.assertIn('JPY', paypal['checkout_currencies'])
        self.assertNotIn('BRL', paypal['checkout_currencies'])
        self.assertNotIn('VES', paypal['checkout_currencies'])

    def test_stripe_currency_policy_uses_country_specs(self):
        result = provider_eligibility({'country_code': 'PT', 'currency_code': 'EUR'})
        stripe = next(item for item in result['providers'] if item['provider_code'] == 'stripe')
        self.assertTrue(stripe['eligible'])
        self.assertEqual(stripe['checkout_currencies'], [])
        self.assertEqual(stripe['currency_policy'], 'stripe_country_specs')
