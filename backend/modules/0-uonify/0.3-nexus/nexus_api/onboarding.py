import hashlib
import hmac
from datetime import datetime, timedelta, timezone

from .provider_eligibility import ProviderCountryUnsupported, require_provider


class OnboardingService:
    def __init__(self, repository, stripe, state_secret):
        if not isinstance(state_secret, bytes) or len(state_secret) < 32:
            raise ValueError('state secret must contain at least 32 bytes')
        self.repository = repository
        self.stripe = stripe
        self.state_secret = state_secret

    def start(self, event, company_id, mode, idempotency_key):
        company = self.repository.company(event, company_id)
        try:
            require_provider(company, 'stripe')
        except ProviderCountryUnsupported as error:
            from .stripe_adapter import StripeError
            raise StripeError('provider_country_unsupported', str(error)) from error
        state = hmac.new(self.state_secret,
                         f'{company_id}:{idempotency_key}:stripe'.encode(), hashlib.sha256).hexdigest()
        expires_at = datetime.now(timezone.utc) + timedelta(minutes=15)
        started = self.repository.start(event, company_id, 'STRIPE', mode, hashlib.sha256(state.encode()).hexdigest(),
                                        expires_at, idempotency_key)
        action = self.stripe.start(mode, state, company, idempotency_key)
        current = self.repository.mark_action(event, company_id, started['attempt_id'], started['version'],
                                              action.get('account_ref'))
        return {
            'schema_version': 'payment-provider-onboarding-v1',
            'connection_ref': current['connection_ref'], 'provider_code': 'stripe',
            'setup_mode': mode, 'status': 'ACTION_REQUIRED',
            'action': {'type': 'REDIRECT', 'url': action['url'], 'expires_at': expires_at.isoformat()},
            'version': current['version'],
        }

    def resume(self, event, company_id, idempotency_key):
        state = hmac.new(self.state_secret,
                         f'{company_id}:{idempotency_key}:stripe:resume'.encode(), hashlib.sha256).hexdigest()
        expires_at = datetime.now(timezone.utc) + timedelta(minutes=15)
        current = self.repository.resume(event, company_id, 'STRIPE',
                                         hashlib.sha256(state.encode()).hexdigest(), expires_at, idempotency_key)
        action_url = self.stripe.account_link(current['provider_account_ref'], state, idempotency_key)
        return {
            'schema_version': 'payment-provider-onboarding-v1',
            'connection_ref': current['connection_ref'], 'provider_code': 'stripe',
            'setup_mode': current['setup_mode'], 'status': 'ACTION_REQUIRED',
            'action': {'type': 'REDIRECT', 'url': action_url, 'expires_at': expires_at.isoformat()},
            'version': current['version'],
        }
