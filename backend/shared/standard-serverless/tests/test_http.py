from decimal import Decimal
import json
from unittest import TestCase

from standard_serverless.http import exact_json, parse_body_exact
from tenant_security.http import HttpError


class ExactJsonTests(TestCase):
    def test_request_decimals_remain_exact_and_versions_remain_integers(self):
        value = parse_body_exact({'body': '{"stock":123456789012.123456,"version":2}'})
        self.assertEqual(value['stock'], Decimal('123456789012.123456'))
        self.assertIs(type(value['version']), int)

    def test_base64_json_is_exact_and_invalid_values_are_rejected(self):
        import base64
        raw = base64.b64encode(b'{"quantity":0.100001}').decode()
        self.assertEqual(parse_body_exact({'body': raw, 'isBase64Encoded': True})['quantity'], Decimal('0.100001'))
        for raw in ['{"total":NaN}', '{"total":Infinity}', '[]', '{']:
            with self.assertRaises(HttpError): parse_body_exact({'body': raw})
        with self.assertRaises(HttpError): parse_body_exact({'body': 'invalid!', 'isBase64Encoded': True})

    def test_decimal_numbers_remain_json_numbers_without_float_rounding(self):
        value = {'price': Decimal('0.10000000000000000001'), 'quantity': Decimal('1.25'), 'version': Decimal(2)}
        encoded = exact_json(value)
        self.assertIn('0.10000000000000000001', encoded)
        self.assertEqual(json.loads(encoded, parse_float=Decimal), value)
        self.assertEqual(json.loads(encoded)['version'], 2)
        self.assertNotIsInstance(json.loads(encoded)['price'], str)

    def test_strings_and_structural_characters_are_not_interpreted_as_raw_json(self):
        value = {'note': '"price":1, "other":"\\\ná', 'number_as_text': '0.10', 'array': [None, True, Decimal('0.1')]}
        self.assertEqual(json.loads(exact_json(value), parse_float=Decimal), value)

    def test_nonfinite_numbers_and_unsupported_values_fail_closed(self):
        for value in (Decimal('NaN'), Decimal('Infinity'), float('nan'), {1: 'not a JSON key'}, {1, 2}):
            with self.assertRaises((ValueError, TypeError)):
                exact_json(value)
