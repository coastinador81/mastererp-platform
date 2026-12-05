"""PayPal-hosted seller onboarding; only server-retrieved consent enables payments."""
import hashlib
import hmac
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode, urlsplit

from .paypal_client import PayPalError, identifier
from .provider_eligibility import require_provider, ProviderCountryUnsupported

PAYMENT_SCOPE = 'https://uri.paypal.com/services/payments/realtimepayment'
REFUND_SCOPE = 'https://uri.paypal.com/services/payments/refund'


class PayPalOnboarding:
    def __init__(self, authority, client, state_secret: bytes, redirect_url: str):
        if not isinstance(state_secret, bytes) or len(state_secret) < 32:
            raise PayPalError('provider_configuration_required')
        url = urlsplit(redirect_url)
        if url.scheme != 'https' or not url.netloc or url.query or url.fragment or url.username:
            raise PayPalError('provider_configuration_required')
        self.authority, self.client = authority, client
        self.state_secret, self.redirect_url = state_secret, redirect_url

    def start(self, event, company_id, key, consent):
        if consent is not True:
            raise PayPalError('paypal_consent_required')
        company = self.authority.company(event, company_id)
        try:
            require_provider(company, 'paypal')
        except ProviderCountryUnsupported:
            raise PayPalError('provider_country_unsupported') from None
        tenant = {k.lower(): v for k, v in event['headers'].items()}['x-tenant-id']
        state = hmac.new(self.state_secret, f'{tenant}:{company_id}:{key}:paypal'.encode(),
                         hashlib.sha256).hexdigest()
        attempt = self.authority.paypal(event, 'start', company_id=company_id,
            state_hash=hashlib.sha256(state.encode()).hexdigest(),
            expires_at=(datetime.now(timezone.utc) + timedelta(minutes=20)).isoformat(), key=key)
        if attempt['status'] == 'CONNECTED':
            return self.connection(event, company_id)
        returned = self.redirect_url + '?' + urlencode({'paypal_state': state, 'paypal_company': company_id})
        result = self.client.request('POST', '/v2/customer/partner-referrals', {
            'tracking_id': attempt['tracking_id'], 'legal_country_code': company['country_code'],
            'partner_config_override': {'return_url': returned},
            'operations': [{'operation': 'API_INTEGRATION', 'api_integration_preference': {
                'rest_api_integration': {'integration_method': 'PAYPAL', 'integration_type': 'THIRD_PARTY',
                    'third_party_details': {'features': ['PAYMENT', 'REFUND']}}}}],
            'products': ['EXPRESS_CHECKOUT'],
            'legal_consents': [{'type': 'SHARE_DATA_CONSENT', 'granted': True}],
        })
        links = result.get('links')
        if not isinstance(links, list):
            raise PayPalError('invalid_paypal_referral')
        action = next((item.get('href') for item in links if isinstance(item, dict)
                       and item.get('rel') == 'action_url'), None)
        try:
            url = urlsplit(action)
            if not isinstance(action, str) or url.scheme != 'https' \
                    or url.netloc != 'www.sandbox.paypal.com' or url.fragment:
                raise ValueError()
        except (TypeError, ValueError):
            raise PayPalError('invalid_paypal_referral') from None
        return {'schema_version': 'payment-provider-onboarding-v1', 'provider_code': 'paypal',
                'status': 'ACTION_REQUIRED', 'connection_ref': attempt['connection_ref'],
                'version': attempt['version'], 'action': {'type': 'REDIRECT', 'url': action}}

    def connection(self, event, company_id):
        return {'schema_version': 'payment-provider-connection-v1',
                **self.authority.paypal(event, 'read', company_id=company_id)}

    def verify(self, event, company_id, state=None):
        # Context is authorized even for manual refresh; return query IDs are never authoritative.
        context = self.authority.paypal(event, 'context', company_id=company_id,
            state_hash=hashlib.sha256(state.encode()).hexdigest() if state else None)
        base = f'/v1/customer/partners/{self.client.settings.partner_merchant_id}/merchant-integrations'
        merchant = context.get('provider_account_ref')
        if not merchant:
            tracked = self.client.request('GET', base, query={'tracking_id': context['tracking_id']})
            merchant = tracked.get('merchant_id')
            if not merchant:
                return self.connection(event, company_id)
        status = self.client.request('GET', base + '/' + identifier(merchant))
        company = self.authority.company(event, company_id)
        if status.get('country') != company['country_code']:
            raise PayPalError('paypal_merchant_country_mismatch')
        evidence = merchant_capabilities(status, merchant, self.client.settings.client_id, context['tracking_id'])
        self.authority.paypal(event, 'complete', company_id=company_id,
            attempt_id=context['attempt_id'], version=context['version'], **evidence)
        return self.connection(event, company_id)


def merchant_capabilities(value, merchant_id, client_id, tracking_id):
    if not isinstance(value, dict):
        raise PayPalError('invalid_paypal_merchant')
    if value.get('merchant_id') != merchant_id or value.get('tracking_id') != tracking_id:
        raise PayPalError('paypal_merchant_mismatch')
    integrations = value.get('oauth_integrations') or []
    if not isinstance(integrations, list):
        raise PayPalError('invalid_paypal_merchant')
    scopes = set()
    for integration in integrations:
        if not isinstance(integration, dict):
            continue
        consents = integration.get('oauth_third_party') or []
        if not isinstance(consents, list):
            raise PayPalError('invalid_paypal_merchant')
        for consent in consents:
            if isinstance(consent, dict) and consent.get('partner_client_id') == client_id:
                granted = consent.get('scopes') or []
                if not isinstance(granted, list):
                    raise PayPalError('invalid_paypal_merchant')
                scopes.update(item for item in granted if isinstance(item, str))
    products = value.get('products') or []
    capabilities = value.get('capabilities') or []
    if not isinstance(products, list) or not isinstance(capabilities, list):
        raise PayPalError('invalid_paypal_merchant')
    checkout = any(isinstance(item, dict) and item.get('name') == 'PAYPAL_CHECKOUT'
                   and item.get('status') == 'ACTIVE' for item in capabilities)
    express = any(isinstance(item, dict) and item.get('name') == 'EXPRESS_CHECKOUT'
                  and item.get('status') == 'ACTIVE' for item in products)
    ready = value.get('payments_receivable') is True and value.get('primary_email_confirmed') is True \
        and {PAYMENT_SCOPE, REFUND_SCOPE}.issubset(scopes) and (checkout or express)
    return {'merchant_id': identifier(merchant_id), 'ready': ready,
            'email_confirmed': value.get('primary_email_confirmed') is True,
            'payments_receivable': value.get('payments_receivable') is True,
            'consent_verified': {PAYMENT_SCOPE, REFUND_SCOPE}.issubset(scopes),
            'checkout_capable': checkout or express}
