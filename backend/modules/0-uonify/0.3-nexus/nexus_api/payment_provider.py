"""Internal checkout boundary; authorization and persistence stay in the authority."""
from dataclasses import dataclass
from typing import Any, Mapping, Protocol


@dataclass(frozen=True)
class CheckoutRedirect:
    provider_code: str
    external_id: str
    url: str


class CheckoutProvider(Protocol):
    def initiate(self, payment: Mapping[str, Any], success_url: str,
                 cancel_url: str, idempotency_key: str) -> CheckoutRedirect: ...


class StripeCheckoutProvider:
    """Compatibility bridge: preserves Stripe payload, URLs and idempotency key."""

    def __init__(self, stripe):
        self.stripe = stripe

    def initiate(self, payment: Mapping[str, Any], success_url: str,
                 cancel_url: str, idempotency_key: str) -> CheckoutRedirect:
        session = self.stripe.create_checkout_session(
            payment['provider_account_ref'], payment, success_url, cancel_url,
            f'{idempotency_key}:allowed-methods-v1',
        )
        return CheckoutRedirect('stripe', session['session_id'], session['url'])
