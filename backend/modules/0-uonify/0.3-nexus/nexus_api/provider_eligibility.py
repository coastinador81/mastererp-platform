"""Elegibilidad comercial de proveedores según el país legal de la empresa."""

# PayPal REST presentment currencies; restricted currencies require an in-country merchant.
# https://developer.paypal.com/reference/currency-codes
PAYPAL_CHECKOUT_CURRENCIES = frozenset(
    'AUD BRL CAD CNY CZK DKK EUR HKD HUF ILS JPY MYR MXN TWD NZD NOK PHP PLN GBP SGD SEK CHF THB USD'.split())
PAYPAL_DOMESTIC_CURRENCIES = {'BRL': 'BR', 'CNY': 'CN', 'MYR': 'MY'}
PAYPAL_ZERO_DECIMAL = frozenset({'HUF', 'JPY', 'TWD'})


def paypal_currencies(country):
    return sorted(currency for currency in PAYPAL_CHECKOUT_CURRENCIES
                  if PAYPAL_DOMESTIC_CURRENCIES.get(currency, country) == country)


POLICY_VERSION = '2026-12-04'

# Fuente: https://stripe.com/global (revisada 2026-11-27).
STRIPE_COUNTRIES = frozenset({
    'AE', 'AT', 'AU', 'BE', 'BG', 'BR', 'CA', 'CH', 'CI', 'CY', 'CZ', 'DE',
    'DK', 'EE', 'ES', 'FI', 'FR', 'GB', 'GH', 'GI', 'GR', 'HK', 'HR', 'HU',
    'ID', 'IE', 'IN', 'IT', 'JP', 'KE', 'LI', 'LT', 'LU', 'LV', 'MT', 'MX',
    'MY', 'NG', 'NL', 'NO', 'NZ', 'PL', 'PT', 'RO', 'SE', 'SG', 'SI', 'SK',
    'TH', 'US', 'ZA',
})

# Business sellers, onboard before payment, PayPal Checkout. Send-only excluded.
# https://developer.paypal.com/platforms/seller-onboarding (reviewed 2026-12-04).
# Country eligibility does not substitute for verified merchant capabilities.
PAYPAL_COUNTRIES = frozenset("AL DZ AD AG AR AU AT BS BH BB BE BZ BM BA BW BR BG CA KY CL CN CO CR HR CY CZ DK DM DO EC EG SV EE FO FI FJ FR GF PF GE DE GI GR GL GD GP GT HN HK HU IS IN ID IE IT JM JP JO KZ KE KW LV LS LI LT LU MW MY MT MQ MU YT MX MD MC MA MZ NL NC NZ NI NO OM PW PA PE PH PL PT QA RE RO SM SA SN RS SC SG SK SI ZA KR ES KN LC SZ SE CH TW TH TT TC AE GB US UY VE VN".split())


def provider_eligibility(company):
    country = str(company.get('country_code') or '').upper()
    currency = str(company.get('currency_code') or '').upper()
    if len(country) != 2 or len(currency) != 3:
        raise ValueError('invalid company jurisdiction')
    providers = (
        _provider('stripe', country, country in STRIPE_COUNTRIES,
                  'Stripe no admite empresas establecidas en este país.'),
        _provider('paypal', country, country in PAYPAL_COUNTRIES,
                  'PayPal no está habilitado para este país en la política revisada.'),
    )
    return {'schema_version': 'payment-provider-eligibility-v1',
            'policy_version': POLICY_VERSION, 'country_code': country,
            'currency_code': currency, 'providers': list(providers)}


def require_provider(company, provider_code):
    result = provider_eligibility(company)
    provider = next((item for item in result['providers']
                     if item['provider_code'] == provider_code.lower()), None)
    if not provider or not provider['eligible']:
        raise ProviderCountryUnsupported(provider['reason'] if provider else
                                         'Proveedor no evaluado para este país.')
    return result


def _provider(code, country, eligible, reason):
    return {'provider_code': code, 'eligible': eligible,
            'reason': None if eligible else reason,
            'checkout_currencies': paypal_currencies(country) if code == 'paypal' and eligible else [],
            'currency_policy': 'merchant_country' if code == 'paypal' else 'stripe_country_specs'}


class ProviderCountryUnsupported(RuntimeError):
    pass
