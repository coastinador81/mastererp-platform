import unittest
from ecommerce_api.manual_payments import validate_custom_methods, declaration_fields
from tenant_security.http import HttpError


class ManualPaymentsTests(unittest.TestCase):
    def method(self, **extra):
        return {'id':'mbway', 'name':'MB WAY manual', 'instructions':'Dados reais do destinatário', 'enabled':True, **extra}

    def test_legacy_methods_and_new_fields_are_accepted(self):
        validate_custom_methods([self.method()])
        validate_custom_methods([self.method(referenceFormat='text', fields=[{'id':'phone','label':'Telefone','type':'tel','required':True}])])
        self.assertEqual(declaration_fields({'phone':' +351912345678 '}), {'phone':'+351912345678'})

    def test_invalid_or_ambiguous_method_definitions_are_rejected(self):
        field={'id':'phone','label':'Telefone','type':'tel','required':True}
        for extra in ({'fields':[field,field]}, {'fields':[dict(field,type='password')]}, {'fields':[dict(field,required='true')]},
                      {'fields':[dict(field,label='')]}, {'referenceFormat':'script'}, {'fields':[field]*6}):
            with self.subTest(extra=extra), self.assertRaises(HttpError):
                validate_custom_methods([self.method(**extra)])
        with self.assertRaises(HttpError):
            validate_custom_methods([self.method(),self.method()])

    def test_declarations_cannot_claim_paid_status_or_send_unbounded_objects(self):
        for values in ([], {'phone':123}, {'phone':'a'*121}, {'phone':'abc\n123'}, {'paid':True}, {str(i):'x' for i in range(6)}):
            with self.subTest(values=values), self.assertRaises(HttpError):
                declaration_fields(values)

    def test_repository_forwards_fields_only_to_custom_payment_snapshot(self):
        from unittest.mock import Mock
        from ecommerce_api.repository import EcommerceRepository
        connection = Mock()
        connection.execute.return_value.fetchone.return_value = {'value': {'id': 'order'}}
        payload = {'payment_method':'custom', 'payment_method_id':'mbway', 'payment_reference':'MB-1234',
                   'payment_fields':{'phone':'+351912345678'}, 'domain':'shop', 'items':[], 'delivery':{},
                   'delivery_method_id':'delivery', 'node_id':'node'}
        EcommerceRepository(connection).checkout({'iss':'issuer','sub':'subject'},payload,'key')
        payment = connection.execute.call_args.args[1][6]
        self.assertEqual(payment, {'method':'custom','methodId':'mbway','reference':'MB-1234','fields':{'phone':'+351912345678'}})
        self.assertNotIn('status', payment)
        self.assertNotIn('paid', payment)
