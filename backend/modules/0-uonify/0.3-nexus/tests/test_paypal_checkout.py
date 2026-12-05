import unittest
from unittest.mock import Mock
from nexus_api.paypal_checkout import PayPalCheckout
from nexus_api.paypal_adapter import PayPalAdapter
from nexus_api.paypal_client import PayPalError
from test_paypal_adapter import Client, payment, order

class PayPalCheckoutTests(unittest.TestCase):
    def test_disconnected_cannot_capture_but_can_reconcile_completed(self):
        client = Client(order('APPROVED'))
        with self.assertRaises(PayPalError): PayPalAdapter(client).capture(payment(), 'ORDER12345', allow_capture=False)
        self.assertEqual([call[0] for call in client.calls], ['GET'])
        result = PayPalAdapter(Client(order('COMPLETED', 'COMPLETED'))).capture(payment(), 'ORDER12345', allow_capture=False)
        self.assertEqual(result['status'], 'PAID')

    def test_resume_reuses_persisted_order(self):
        client = Client(order()); stored = {**payment(), 'external_id': 'ORDER12345'}
        PayPalAdapter(client).initiate(stored, 'https://shop.test/result', 'https://shop.test/cancel', 'new-key')
        self.assertEqual(client.calls[0][0], 'GET')
        self.assertTrue(client.calls[0][1].endswith('/ORDER12345'))

    def test_paid_attempt_never_calls_provider_again(self):
        authority, client = Mock(), Mock()
        authority.paypal_payment.side_effect = [{'status': 'PAID'}, {'payment_status': 'PAID'}]
        result = PayPalCheckout(authority, client).capture({}, payment()['order_id'])
        self.assertEqual(result['payment_status'], 'PAID');client.request.assert_not_called()

    def test_signed_webhook_rechecks_provider_without_capture(self):
        authority = Mock();authority.paypal_event.return_value = {**payment(), 'external_id': 'ORDER12345'}
        client = Client(order('COMPLETED', 'COMPLETED'))
        event = {'id': 'event-123456', 'event_type': 'PAYMENT.CAPTURE.COMPLETED', 'create_time': '2026-12-04T00:00:00Z',
            'resource': {'id': 'CAPTURE12345', 'supplementary_data': {'related_ids': {'order_id': 'ORDER12345'}}}}
        PayPalCheckout(authority, client).webhook(event)
        self.assertEqual([call[0] for call in client.calls], ['GET'])
        self.assertEqual(authority.paypal_event.call_args.kwargs['merchant_id'], payment()['provider_account_ref'])

    def test_early_unbound_webhook_requests_retry(self):
        authority = Mock();authority.paypal_event.return_value = None
        with self.assertRaises(PayPalError): PayPalCheckout(authority, Mock()).webhook({
            'id': 'event-123456', 'event_type': 'PAYMENT.CAPTURE.COMPLETED', 'resource': {'id': 'CAPTURE12345'}})

if __name__ == '__main__': unittest.main()
