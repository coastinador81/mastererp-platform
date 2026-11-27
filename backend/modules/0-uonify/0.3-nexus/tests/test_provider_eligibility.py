import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nexus_api.provider_eligibility import (ProviderCountryUnsupported,
                                              provider_eligibility, require_provider)


class ProviderEligibilityTests(unittest.TestCase):
    def test_venezuela_offers_international_and_local_alternatives(self):
        value = provider_eligibility({'country_code': 'VE', 'currency_code': 'VES'})
        providers = {item['provider_code']: item for item in value['providers']}
        self.assertFalse(providers['stripe']['eligible'])
        self.assertTrue(providers['paypal']['eligible'])
        self.assertTrue(providers['mercantil']['eligible'])
        self.assertTrue(providers['banesco']['eligible'])
        self.assertTrue(providers['instapago']['eligible'])
        with self.assertRaises(ProviderCountryUnsupported):
            require_provider({'country_code': 'VE', 'currency_code': 'VES'}, 'stripe')

    def test_portugal_offers_stripe_and_paypal(self):
        value = provider_eligibility({'country_code': 'PT', 'currency_code': 'EUR'})
        providers = {item['provider_code']: item for item in value['providers']}
        self.assertTrue(providers['stripe']['eligible'])
        self.assertTrue(providers['paypal']['eligible'])
        self.assertFalse(providers['mercantil']['eligible'])
        self.assertFalse(providers['banesco']['eligible'])
        self.assertFalse(providers['instapago']['eligible'])

    def test_unknown_country_fails_closed(self):
        value = provider_eligibility({'country_code': 'ZZ', 'currency_code': 'USD'})
        self.assertFalse(any(item['eligible'] for item in value['providers']))

    def test_invalid_company_jurisdiction_is_rejected(self):
        with self.assertRaises(ValueError):
            provider_eligibility({'country_code': '', 'currency_code': 'VES'})


if __name__ == '__main__':
    unittest.main()
