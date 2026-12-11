import unittest
from unittest.mock import Mock, patch
import phonenumbers
from tenant_security.http import HttpError
from ecommerce_api.phone import normalize_phone, phone_countries


class PhoneTest(unittest.TestCase):
    def test_national_and_international_numbers_have_one_stored_form(self):
        for entered in ('912 345 678', '+351 912345678'):
            self.assertEqual(normalize_phone(entered, 'PT'), ('+351912345678', 'PT'))
        self.assertEqual(normalize_phone('0412 1234567', 'VE'), ('+584121234567', 'VE'))
        self.assertEqual(normalize_phone('4241234567', 'VE'), ('+584241234567', 'VE'))

    def test_country_is_not_just_a_shared_calling_prefix(self):
        number = phonenumbers.example_number('CA')
        entered = phonenumbers.format_number(number, phonenumbers.PhoneNumberFormat.E164)
        self.assertEqual(normalize_phone(entered, 'CA')[1], 'CA')
        with self.assertRaises(HttpError):
            normalize_phone(entered, 'US')
        for entered, country in [('+351912345678', 'VE'), ('123', 'PT'),
                                 ('+351 abc', 'PT'), ('+351912345678', []),
                                 ('+351912345678 ext 2', 'PT')]:
            with self.assertRaises(HttpError):
                normalize_phone(entered, country)

    def test_only_reference_data_is_cached_and_mutating_a_result_cannot_poison_it(self):
        clock = [0]
        connection = Mock()
        connection.execute.return_value.fetchone.return_value = {'value': {
            'version': 'test-v1', 'items': [{'country': 'PT', 'callingCode': '351'}]}}
        with patch('ecommerce_api.phone._reference', None), patch('ecommerce_api.phone._reference_until', 0), \
                patch('ecommerce_api.phone.monotonic', side_effect=lambda: clock[0]):
            first = phone_countries(connection)
            first['items'][0]['callingCode'] = '999'
            self.assertEqual(phone_countries(connection)['items'][0]['callingCode'], '351')
            self.assertEqual(connection.execute.call_count, 1)
            clock[0] = 86401
            phone_countries(connection)
            self.assertEqual(connection.execute.call_count, 2)
