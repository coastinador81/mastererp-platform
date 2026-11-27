"""Elegibilidad comercial de proveedores según el país legal de la empresa."""

POLICY_VERSION = '2026-11-27'

# Fuente: https://stripe.com/global (revisada 2026-11-27).
STRIPE_COUNTRIES = frozenset({
    'AE', 'AT', 'AU', 'BE', 'BG', 'BR', 'CA', 'CH', 'CI', 'CY', 'CZ', 'DE',
    'DK', 'EE', 'ES', 'FI', 'FR', 'GB', 'GH', 'GI', 'GR', 'HK', 'HR', 'HU',
    'ID', 'IE', 'IN', 'IT', 'JP', 'KE', 'LI', 'LT', 'LU', 'LV', 'MT', 'MX',
    'MY', 'NG', 'NL', 'NO', 'NZ', 'PL', 'PT', 'RO', 'SE', 'SG', 'SI', 'SK',
    'TH', 'US', 'ZA',
})

# NEXUS solo publica aquí países contrastados para este corte. La ausencia falla
# cerrada y evita prometer onboarding sin revisar el contrato regional de PayPal.
PAYPAL_COUNTRIES = frozenset({'PT', 'VE'})

# Alternativas locales contrastadas para empresas venezolanas. Mercantil y
# Banesco publican APIs/botones de pago; InstaPago publica su guía de integración
# y figura como plataforma Merchant autorizada por Mercantil.
VENEZUELA_PAYMENT_PROVIDERS = frozenset({'mercantil', 'banesco', 'instapago'})


def provider_eligibility(company):
    country = str(company.get('country_code') or '').upper()
    currency = str(company.get('currency_code') or '').upper()
    if len(country) != 2 or len(currency) != 3:
        raise ValueError('invalid company jurisdiction')
    providers = (
        _provider('stripe', country in STRIPE_COUNTRIES,
                  'Stripe no admite empresas establecidas en este país.'),
        _provider('paypal', country in PAYPAL_COUNTRIES,
                  'PayPal no está habilitado para este país en la política revisada.'),
        *(_provider(code, country == 'VE',
                    'Este proveedor local solo está disponible para empresas establecidas en Venezuela.')
          for code in sorted(VENEZUELA_PAYMENT_PROVIDERS)),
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


def _provider(code, eligible, reason):
    return {'provider_code': code, 'eligible': eligible,
            'reason': None if eligible else reason}


class ProviderCountryUnsupported(RuntimeError):
    pass
