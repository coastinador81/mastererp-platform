from decimal import Decimal
from unittest import TestCase
from unittest.mock import Mock
from tenant_security.http import HttpError
from ecommerce_api.dynamo_checkout_values import price_lines, settle, payment_snapshot

PRODUCT='00000000-0000-0000-0000-000000000001'


class CheckoutValuesTests(TestCase):
    def test_variant_prices_use_server_catalog_not_client_price(self):
        store=Mock();store.get.return_value={'estado':'ACTIVE','nombre':'Product','precio':Decimal('0.12345'),
          'atributos':{'_catalog':{'variants':[{'key':'large','price_delta':Decimal('0.02'),'active':True}]}}}
        lines=price_lines(store,[{'product_id':PRODUCT,'quantity':'2','variant_key':'large','price':'0.01'}])
        self.assertEqual(lines[0]['unit_price'],Decimal('0.14345'))
        self.assertEqual(lines[0]['subtotal'],Decimal('0.28690'))
        with self.assertRaises(HttpError):price_lines(store,[{'product_id':PRODUCT,'quantity':'1'}])
        with self.assertRaises(HttpError):price_lines(store,[{'product_id':PRODUCT,'quantity':'1','variant_key':'other'}])
    def test_subtotal_rounds_once_to_currency_and_keeps_unit_precision(self):
        store=Mock();store.get.return_value={'decimales':2}
        lines=[{'subtotal':Decimal('0.004')},{'subtotal':Decimal('0.004')}]
        result=settle(store,'EUR',lines,Decimal('0.005'))
        self.assertEqual(result,{'currency':'EUR','subtotal':Decimal('0.01'),'delivery_fee':Decimal('0.01'),'total':Decimal('0.02')})
    def test_global_transfer_can_create_pending_order_without_reference(self):
        recipient={'schemaVersion':2,'accountHolder':'Salas Correia','accountDetails':'IBAN PT test','bankAddress':'Lisboa','customerInformation':'Pay before shipping','showOnConfirmation':True}
        result=payment_snapshot({'payments':{'transferencia':True},'paymentDetails':{'bankTransfer':recipient}}, {'method':'transfer'})
        self.assertEqual(result['status'],'PENDING_VERIFICATION')
        self.assertIsNone(result['reference'])
        self.assertEqual(result['recipient'],recipient)
    def test_custom_global_phone_and_fields_never_settle(self):
        method={'id':'manual','name':'Global transfer','instructions':'Follow bank instructions','enabled':True,'referenceFormat':'text',
                'fields':[{'id':'phone','label':'Telephone','type':'tel','required':True}]}
        configuration={'paymentDetails':{'customMethods':[method]}}
        payment={'method':'custom','methodId':'manual','reference':'PT-1234','fields':{'phone':'+351912345678'}}
        result=payment_snapshot(configuration,payment)
        self.assertEqual(result['status'],'PENDING_VERIFICATION')
        for bad in [{'phone':'04121234567'},{'phone':'+351912345678','paid':'true'},{}]:
            with self.assertRaises(HttpError):payment_snapshot(configuration,{**payment,'fields':bad})
    def test_legacy_mobile_requires_reference_and_recipient(self):
        configuration={'payments':{'pago-movil':True},'paymentDetails':{'mobilePayment':{'document':'V12345678','bankCode':'0102','phone':'04121234567'}}}
        self.assertEqual(payment_snapshot(configuration,{'method':'mobile','reference':'001234'})['status'],'PENDING_VERIFICATION')
        with self.assertRaises(HttpError):payment_snapshot(configuration,{'method':'mobile','reference':'ABC-1234'})
        with self.assertRaises(HttpError):payment_snapshot({}, {'method':'mobile','reference':'001234'})
    def test_stripe_order_requires_store_opt_in_and_never_declares_payment(self):
        result=payment_snapshot({'paymentProviders':{'stripe':{'enabled':True}}}, {'method':'stripe','reference':'fake-paid'})
        self.assertEqual(result,{'method':'stripe','status':'PENDING_PAYMENT','provider':'stripe','environment':'test'})
        for enabled in [None,False,'true',1]:
            with self.assertRaises(HttpError):
                payment_snapshot({'paymentProviders':{'stripe':{'enabled':enabled}}}, {'method':'stripe'})

    def test_stripe_environment_comes_from_server_and_rejects_invalid_mode(self):
        config = {'paymentProviders': {'stripe': {'enabled': True}}}
        payment = {'method': 'stripe', 'environment': 'test'}
        self.assertEqual(payment_snapshot(config, payment, stripe_environment='live')['environment'], 'live')
        self.assertEqual(payment_snapshot(config, {**payment, 'environment': 'live'})['environment'], 'test')
        with self.assertRaises(HttpError):
            payment_snapshot(config, payment, stripe_environment='sandbox')

    def test_paypal_fails_explicitly_until_its_contract_is_ready(self):
        with self.assertRaises(HttpError) as result:payment_snapshot({}, {'method':'paypal'})
        self.assertEqual(result.exception.status,503)
