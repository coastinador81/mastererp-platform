"""Canonical order -> persisted attempt -> verified provider capture."""
from datetime import datetime, timezone
from .paypal_adapter import PayPalAdapter
from .paypal_client import PayPalError


class PayPalCheckout:
    def __init__(self, authority, client):
        self.authority = authority
        self.adapter = PayPalAdapter(client)

    def start(self, event, order_id, domain):
        payment = self.authority.paypal_payment(event, 'start', order_id=order_id, domain=domain)
        base = 'https://' + payment['domain'] + '/paypal-result?order_id=' + payment['order_id']
        redirect = self.adapter.initiate(payment, base, base + '&cancelled=1', '')
        self.authority.paypal_payment(event, 'attach', order_id=order_id, external_id=redirect.external_id)
        return {'schema_version': 'paypal-checkout-v1', 'order_id': order_id, 'url': redirect.url}

    def capture(self, event, order_id):
        payment = self.authority.paypal_payment(event, 'context', order_id=order_id)
        if payment['status'] != 'PAID':
            evidence = self.adapter.capture(payment, payment['external_id'],
                                            allow_capture=payment['capture_allowed'])
            self.record(payment, evidence)
        return self.status(event, order_id)

    def record(self, payment, evidence, event_id=None, created_at=None):
        return self.authority.paypal_event('capture', **evidence,
            merchant_id=payment['provider_account_ref'],
            event_id=event_id or 'reconcile-' + evidence['capture_id'] + '-' + evidence['provider_status'],
            created_at=created_at or datetime.now(timezone.utc).isoformat())

    def status(self, event, order_id):
        return {'schema_version': 'paypal-checkout-status-v1',
                **self.authority.paypal_payment(event, 'status', order_id=order_id)}

    def webhook(self, verified):
        event_type, resource = verified['event_type'], verified['resource']
        if event_type == 'MERCHANT.PARTNER-CONSENT.REVOKED':
            return self.authority.paypal_event('revoke', merchant_id=resource.get('merchant_id'),
                event_id=verified['id'], created_at=verified.get('create_time'))
        if event_type not in {'PAYMENT.CAPTURE.COMPLETED', 'PAYMENT.CAPTURE.PENDING',
                              'PAYMENT.CAPTURE.DECLINED', 'PAYMENT.CAPTURE.DENIED'}:
            return {'received': True, 'ignored': True}
        external_id = resource.get('supplementary_data', {}).get('related_ids', {}).get('order_id')
        payment = self.authority.paypal_event('context', external_id=external_id, capture_id=resource.get('id'))
        if not payment:
            # A create/attach timeout may leave an order temporarily unbound: request redelivery.
            raise PayPalError('paypal_event_not_bound')
        evidence = self.adapter.capture(payment, payment['external_id'], allow_capture=False)
        if evidence['capture_id'] != resource.get('id'):
            raise PayPalError('paypal_capture_mismatch')
        return self.record(payment, evidence, verified['id'], verified.get('create_time'))
