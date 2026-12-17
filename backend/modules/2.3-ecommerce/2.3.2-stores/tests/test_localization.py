import unittest
from ecommerce_api.localization import validate_localization
from tenant_security.http import HttpError


class StoreLocalizationTests(unittest.TestCase):
    def test_optional_for_existing_stores_and_valid_independently_of_currency(self):
        validate_localization({})
        configuration = {'currency': 'USD', 'localization': {
            'baseLocale': 'pt-PT', 'enabledLocales': ['pt-PT', 'es-ES']}}
        validate_localization(configuration)
        self.assertEqual(configuration['currency'], 'USD')

    def test_malformed_unknown_and_missing_base_languages_are_rejected(self):
        for value in [None, [], {}, {'baseLocale': 'pt-PT', 'enabledLocales': ['es-ES']},
                      {'baseLocale': 'en-US', 'enabledLocales': ['en-US']},
                      {'baseLocale': [], 'enabledLocales': []},
                      {'baseLocale': 'pt-PT', 'enabledLocales': ['pt-PT', {}]},
                      {'baseLocale': 'pt-PT', 'enabledLocales': ['pt-PT', 'pt-PT']},
                      {'baseLocale': 'pt-PT', 'enabledLocales': ['pt-PT'], 'tenant': 'other'}]:
            with self.subTest(value=value), self.assertRaises(HttpError) as raised:
                validate_localization({'localization': value})
            self.assertEqual(raised.exception.code, 'invalid_store_localization')

    def test_translations_are_bounded_text_and_do_not_enable_languages(self):
        configuration = {'localization': {'baseLocale': 'pt-PT', 'enabledLocales': ['pt-PT'],
            'messages': {'es-ES': {'storefront.00000000000000000001': 'Guardar'}}}}
        validate_localization(configuration)
        self.assertEqual(configuration['localization']['enabledLocales'], ['pt-PT'])
        for messages in [{'en-US': {}}, {'pt-PT': {'unknown': 'text'}},
                         {'pt-PT': {'storefront.00000000000000000001': '<x>' * 2000}},
                         {'pt-PT': {'storefront.00000000000000000001': 1}},
                         {'pt-PT': {'storefront.00000000000000000001': ''}},
                         []]:
            with self.subTest(messages=messages), self.assertRaises(HttpError):
                validate_localization({'localization': {**configuration['localization'], 'messages': messages}})
