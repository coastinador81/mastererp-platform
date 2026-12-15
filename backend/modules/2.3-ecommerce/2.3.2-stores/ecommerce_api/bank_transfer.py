"""International manual bank transfer details; no claim of bank verification."""
from tenant_security.http import HttpError


def validate_bank_transfer(value):
    allowed = {'schemaVersion', 'accountHolder', 'accountDetails', 'bankAddress', 'customerInformation', 'showOnConfirmation'}
    if not isinstance(value, dict) or set(value) != allowed or type(value.get('schemaVersion')) is not int or value['schemaVersion'] != 2:
        raise HttpError(400, 'Invalid bank transfer settings', code='invalid_bank_transfer')
    for key, minimum, maximum in [('accountHolder',2,120),('accountDetails',5,1500),('bankAddress',0,500),('customerInformation',0,1000)]:
        if not isinstance(value[key], str) or not minimum <= len(value[key].strip()) <= maximum:
            raise HttpError(400, 'Review bank account holder and details', code='invalid_bank_transfer')
    if not isinstance(value['showOnConfirmation'], bool):
        raise HttpError(400, 'Invalid bank transfer confirmation setting', code='invalid_bank_transfer')
