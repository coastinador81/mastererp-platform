import hashlib

from .stripe_adapter import StripeError


class CompletionService:
    def __init__(self, repository, stripe):
        self.repository = repository
        self.stripe = stripe

    def complete(self, event, company_id, state, authorization_code, idempotency_key):
        state_hash = hashlib.sha256(state.encode()).hexdigest()
        attempt = self.repository.resolve(event, company_id, state_hash)
        account_ref = attempt.get('provider_account_ref')
        if attempt['setup_mode'] == 'CONNECT_EXISTING' and attempt['status'] != 'CONNECTED':
            account_ref = self.stripe.exchange_code(authorization_code)
        status = self.stripe.account_status(account_ref)
        company = self.repository.company(event, company_id)
        if status.get('country_code') != company['country_code']:
            raise StripeError('provider_country_mismatch')
        result = self.repository.complete(event, company_id, state_hash, status)
        if result['status'] == 'ACTION_REQUIRED' and attempt['setup_mode'] == 'CREATE_NEW':
            result['action'] = {'type': 'REDIRECT', 'url': self.stripe.account_link(
                account_ref, state, f'{idempotency_key}:continue')}
        return {'schema_version': 'payment-provider-onboarding-v1', **result}
