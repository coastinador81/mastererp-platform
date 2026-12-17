"""Exact provider units, ported from canonical Database schema 170. No FX."""
from decimal import Decimal
import re


STRIPE_ZERO = frozenset('BIF CLP DJF GNF JPY KMF KRW MGA PYG RWF VND VUV XAF XOF XPF'.split())
STRIPE_THREE = frozenset('BHD JOD KWD OMR TND'.split())


def minor_units(provider, currency, amount):
    if provider not in ('STRIPE', 'PAYPAL') or not isinstance(currency, str) or not re.fullmatch('[A-Z]{3}', currency):
        raise ValueError('Invalid payment denomination')
    if isinstance(amount, (bool, float)) or not isinstance(amount, (int, Decimal)):
        raise ValueError('Exact payment amount required')
    amount = Decimal(amount)
    if not amount.is_finite() or amount <= 0:
        raise ValueError('Positive finite payment amount required')
    factor = 100
    if provider == 'STRIPE':
        factor = 1 if currency in STRIPE_ZERO else 1000 if currency in STRIPE_THREE else 100
    elif currency in ('HUF', 'JPY', 'TWD'):
        factor = 1
    units = amount * factor
    if (units != units.to_integral_value() or units > 9223372036854775807
            or provider == 'STRIPE' and currency in ('ISK', 'UGX') and amount != amount.to_integral_value()
            or provider == 'STRIPE' and currency in STRIPE_THREE and units % 10 != 0):
        raise ValueError('Amount cannot be represented by provider')
    return int(units)
