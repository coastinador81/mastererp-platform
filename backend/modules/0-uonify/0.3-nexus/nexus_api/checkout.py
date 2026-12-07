from urllib.parse import quote

from .payment_provider import CheckoutProvider, StripeCheckoutProvider


class CheckoutService:
    def __init__(self, authority, stripe):
        self.authority = authority
        self.stripe = stripe
        self.provider: CheckoutProvider = StripeCheckoutProvider(stripe)

    def start(self, event, domain, order_id, idempotency_key):
        payment = self.authority.checkout_start(event, domain, order_id, idempotency_key)
        safe_domain = payment['domain']
        result_path = f"/payment-result?order_id={quote(str(order_id), safe='')}"
        session = self.provider.initiate(
            payment,
            f"https://{safe_domain}{result_path}&session_id={{CHECKOUT_SESSION_ID}}",
            f"https://{safe_domain}{result_path}&cancelled=1",
            idempotency_key,
        )
        self.authority.checkout_attach(event, payment['attempt_id'], session.external_id)
        return {'schema_version': 'stripe-checkout-session-v1', 'order_id': str(order_id),
                'session_id': session.external_id, 'checkout_url': session.url}
