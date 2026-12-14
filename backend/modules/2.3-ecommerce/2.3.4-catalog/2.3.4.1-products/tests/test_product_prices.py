"""Price validation and PostgreSQL numeric adaptation for product creation."""
import json
import unittest
from decimal import Decimal
from unittest.mock import Mock

from products_api.handler import _request
from products_api.repository import ProductsRepository
from tenant_security.http import HttpError


class ProductPriceTests(unittest.TestCase):
    def test_creation_uses_exact_decimal_for_the_numeric_sql_argument(self):
        for price in (1.99, 0.01, 2, 2.933333):
            with self.subTest(price=price):
                connection = Mock()
                connection.execute.return_value.fetchone.return_value = {"value": {"id": "sample", "version": 1}}
                repository = ProductsRepository(connection)
                repository.get = Mock(return_value={"id": "sample"})
                repository.create({"name": "Sample", "price": price}, "sample-key")
                parameters = connection.execute.call_args.args[1]
                self.assertIsInstance(parameters[2], Decimal)
                self.assertEqual(str(parameters[2]), str(price))

    def test_invalid_prices_are_rejected_before_post_or_patch_writes(self):
        for method in ("POST", "PATCH"):
            for price in (True, False, None, "1.99", 0, -1, float("inf"), float("nan")):
                with self.subTest(method=method, price=price):
                    repository = Mock()
                    event = {"requestContext": {"http": {"method": method}},
                             "headers": {"Idempotency-Key": "sample-key"},
                             "pathParameters": {"product_id": "20000000-0000-0000-0000-000000000001"} if method == "PATCH" else {},
                             "body": json.dumps({"name": "Sample", "price": price, "version": 1})}
                    with self.assertRaises(HttpError):
                        _request(event, repository)
                    repository.create.assert_not_called()
                    repository.update.assert_not_called()

    def test_decimal_updates_keep_existing_jsonb_and_version_contract(self):
        connection = Mock()
        connection.execute.return_value.fetchone.return_value = {"value": {"version": 4}}
        repository = ProductsRepository(connection)
        repository.get = Mock(return_value={"id": "sample"})
        repository.update("sample", {"version": 3, "price": 1.99})
        self.assertEqual(connection.execute.call_args.args[1], ("sample", 3, {"price": 1.99}))
