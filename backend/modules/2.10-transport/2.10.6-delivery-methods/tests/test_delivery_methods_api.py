import json
import unittest
from unittest.mock import Mock

from delivery_methods_api.handler import HttpError, _request

COMPANY = "10000000-0000-0000-0000-000000000001"
METHOD = "20000000-0000-0000-0000-000000000001"
NODE = "30000000-0000-0000-0000-000000000001"


def event(method="GET", item=None, body=None, path="", query=None, headers=None):
    params = {"company_id": COMPANY}
    if item:
        params["delivery_method_id"] = item
    return {"requestContext": {"http": {"method": method, "path": path}},
            "pathParameters": params, "queryStringParameters": query,
            "body": json.dumps(body or {}), "headers": headers or {}}


class DeliveryMethodsApiTests(unittest.TestCase):
    def test_lists_active_methods(self):
        repository = Mock()
        repository.list.return_value = []
        result = _request(event(query={"active": "true", "limit": "25"}), repository)
        self.assertEqual(result, (200, {"items": []}))
        repository.list.assert_called_once_with(COMPANY, True, 25)

    def test_create_requires_idempotency(self):
        with self.assertRaises(HttpError):
            _request(event("POST", body={"type": "PICKUP", "name": "Retiro"},
                           path=f"/v1/companies/{COMPANY}/delivery-methods"), Mock())

    def test_rejects_unknown_type(self):
        with self.assertRaises(HttpError):
            _request(event("POST", body={"type": "DRONE", "name": "Drone"},
                           path=f"/v1/companies/{COMPANY}/delivery-methods",
                           headers={"Idempotency-Key": "test"}), Mock())

    def test_validates_node_ids(self):
        repository = Mock()
        repository.create.return_value = {"id": METHOD}
        body = {"type": "OWN_DELIVERY", "name": "Delivery",
                "configuration": {"node_ids": [NODE], "pricing_rules": []}}
        result = _request(event("POST", body=body,
                                path=f"/v1/companies/{COMPANY}/delivery-methods",
                                headers={"Idempotency-Key": "create-method"}), repository)
        self.assertEqual(result[0], 201)

    def test_update_requires_version_and_change(self):
        with self.assertRaises(HttpError):
            _request(event("PATCH", METHOD, {"version": 1}), Mock())


if __name__ == "__main__":
    unittest.main()
