from decimal import Decimal
from unittest import TestCase
from standard_serverless.payment_units import minor_units


class PaymentUnitTests(TestCase):
    def test_provider_specific_exact_units(self):
        for provider, currency, amount, expected in [('STRIPE', 'EUR', '2.94', 294), ('STRIPE', 'JPY', '294', 294),
                ('STRIPE', 'KWD', '1.23', 1230), ('STRIPE', 'ISK', '2', 200), ('PAYPAL', 'HUF', '20', 20)]:
            self.assertEqual(minor_units(provider, currency, Decimal(amount)), expected)

    def test_unrepresentable_amounts_and_float_inputs_are_rejected(self):
        for provider, currency, amount in [('STRIPE', 'EUR', Decimal('1.001')), ('STRIPE', 'JPY', Decimal('1.1')),
                ('STRIPE', 'KWD', Decimal('1.234')), ('STRIPE', 'ISK', Decimal('1.1')),
                ('STRIPE', 'EUR', Decimal('NaN')), ('STRIPE', 'EUR', 2.94), ('STRIPE', 'EUR', True)]:
            with self.assertRaises(ValueError):
                minor_units(provider, currency, amount)
