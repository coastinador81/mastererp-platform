import unittest
from ecommerce_api.bank_transfer import validate_bank_transfer
from tenant_security.http import HttpError

class InternationalBankTransferTests(unittest.TestCase):
    def valid(self):
        return {'schemaVersion':2,'accountHolder':'Salas Correia','accountDetails':'IBAN PT50 QA account; BIC QA','bankAddress':'Lisboa','customerInformation':'Indique o número da encomenda','showOnConfirmation':True}
    def test_global_details_do_not_require_venezuelan_document_or_bank_code(self):
        validate_bank_transfer(self.valid())
        for details in ['IBAN PT50 QA','Account 12345678; routing 123456789','Cuenta y sucursal bancaria']:
            validate_bank_transfer({**self.valid(),'accountDetails':details})
    def test_bounded_fields_and_exact_schema_are_required(self):
        for patch in [{'accountHolder':''},{'accountDetails':''},{'accountDetails':'a'*1501},{'showOnConfirmation':'true'},{'schemaVersion':True},{'paid':True}]:
            with self.subTest(patch=patch),self.assertRaises(HttpError):
                validate_bank_transfer({**self.valid(),**patch})
