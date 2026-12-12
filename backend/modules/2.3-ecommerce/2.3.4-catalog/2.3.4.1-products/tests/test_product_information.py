import json
import unittest
from unittest.mock import Mock
from products_api.handler import _request
from products_api.information import validate_information
from tenant_security.http import HttpError


def event(method, product_id=None, body=None):
    return {"requestContext": {"http": {"method": method}},
            "pathParameters": {"product_id": product_id} if product_id else {},
            "headers": {"Idempotency-Key": "information-test"}, "body": json.dumps(body or {})}


class ProductInformationTests(unittest.TestCase):
    def test_create_and_patch_forward_facts_to_versioned_storage(self):
        facts = {"itf": "01234567890123", "ingredients": "Water", "allergens": "Milk",
                 "nutrition": "42 kcal / 100 ml", "details": "Pack", "logistics": "Keep dry",
                 "technical_sheet_url": "https://example.com/sheet.pdf"}
        for method in ("POST", "PATCH"):
            repo = Mock()
            payload = {"name": "Product", "price": 2, "attributes": {"sku": "KEEP", "product_information": facts}}
            product_id = "20000000-0000-0000-0000-000000000001" if method == "PATCH" else None
            if product_id:
                payload["version"] = 7
            _request(event(method, product_id, payload), repo)
            stored = repo.update.call_args.args[1] if product_id else repo.create.call_args.args[0]
            self.assertEqual(stored, payload)

    def test_empty_object_clears_information_and_legacy_attributes_remain_valid(self):
        for attributes in ({"product_information": {}}, {"sku": "legacy"}):
            validate_information(attributes)

    def test_invalid_facts_fail_before_repository_write(self):
        for facts in ([], None, {"expiry_date": "2099-01-01"}, {"ingredients": []},
                      {"nutrition": "a" * 4001}, {"itf": "123"}, {"allergens": "  "},
                      {"technical_sheet_url": "javascript:alert(1)"},
                      {"technical_sheet_url": "https://user:pass@example.com/file"},
                      {"technical_sheet_url": "https://example.com/ bad"}):
            with self.subTest(facts=facts):
                repo = Mock()
                with self.assertRaises(HttpError):
                    _request(event("POST", body={"name": "P", "price": 1,
                             "attributes": {"product_information": facts}}), repo)
                repo.create.assert_not_called()
