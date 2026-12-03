import json
import unittest
from unittest.mock import Mock

from delivery_methods_api.handler import HttpError, _request
from delivery_methods_api.repository import DeliveryMethodsRepository

COMPANY = "10000000-0000-0000-0000-000000000001"
METHOD = "20000000-0000-0000-0000-000000000001"
NODE = "30000000-0000-0000-0000-000000000001"
STORE = "40000000-0000-0000-0000-000000000001"


def event(method="GET", item=None, body=None, path="", query=None, headers=None, store=None):
    params = {"company_id": COMPANY}
    if item:
        params["delivery_method_id"] = item
    if store:
        params["store_id"] = store
    return {"requestContext": {"http": {"method": method, "path": path}},
            "pathParameters": params, "queryStringParameters": query,
            "body": json.dumps(body or {}), "headers": headers or {}}


class DeliveryMethodsApiTests(unittest.TestCase):
    def test_repository_casts_list_limit_to_integer(self):
        connection = Mock(); connection.execute.return_value.fetchone.return_value = {"value": []}
        DeliveryMethodsRepository(connection).list(COMPANY, True, None, 100)
        query = connection.execute.call_args.args[0]
        self.assertIn("%s::integer", query)

    def test_lists_active_methods(self):
        repository = Mock()
        repository.list.return_value = []
        result = _request(event(query={"active": "true", "limit": "25"}), repository)
        self.assertEqual(result, (200, {"items": []}))
        repository.list.assert_called_once_with(COMPANY, True, None, 25)

    def test_lists_only_archived_methods_when_requested(self):
        repository = Mock(); repository.list.return_value = []
        result = _request(event(query={"status": "ARCHIVED"}), repository)
        self.assertEqual(result, (200, {"items": []}))
        repository.list.assert_called_once_with(COMPANY, None, "ARCHIVED", 50)

    def test_create_requires_idempotency(self):
        repository = Mock(); repository.company_currency.return_value = "USD"
        with self.assertRaises(HttpError):
            _request(event("POST", body={"type": "PICKUP", "name": "Retiro"},
                           path=f"/v1/companies/{COMPANY}/delivery-methods"), repository)

    def test_rejects_unknown_type(self):
        with self.assertRaises(HttpError):
            _request(event("POST", body={"type": "DRONE", "name": "Drone"},
                           path=f"/v1/companies/{COMPANY}/delivery-methods",
                           headers={"Idempotency-Key": "test"}), Mock())

    def test_validates_node_ids(self):
        repository = Mock()
        repository.company_currency.return_value = "EUR"
        repository.create.return_value = {"id": METHOD}
        body = {"type": "OWN_DELIVERY", "name": "Delivery",
                "configuration": {"node_ids": [NODE], "pricing_rules": []}}
        result = _request(event("POST", body=body,
                                path=f"/v1/companies/{COMPANY}/delivery-methods",
                                headers={"Idempotency-Key": "create-method"}), repository)
        self.assertEqual(result[0], 201)

    def test_rejects_invalid_pricing_rule_when_saving(self):
        repository = Mock(); repository.company_currency.return_value = "USD"
        body = {"type": "OWN_DELIVERY", "name": "Delivery",
                "configuration": {"node_ids": [NODE], "pricing_rules": [{
                    "kind": "DISTANCE", "currency": "USD", "base_fee": -1}]}}
        with self.assertRaises(HttpError):
            _request(event("POST", body=body,
                           path=f"/v1/companies/{COMPANY}/delivery-methods",
                           headers={"Idempotency-Key": "invalid-pricing"}), repository)

    def test_quote_preview_delegates_to_canonical_calculator(self):
        repository = Mock(); repository.preview_quote.return_value = {"eligible": True, "fee": 3.5}
        repository.company_currency.return_value = "USD"
        body = {"rule": {"kind": "DISTANCE", "currency": "USD", "base_fee": 2,
                         "included_km": 5, "per_extra_km": .5, "maximum_km": 15},
                "subtotal": 20, "distance_km": 8}
        result = _request(event("POST", body=body,
                                path=f"/v1/companies/{COMPANY}/delivery-methods/quote-preview"), repository)
        self.assertEqual(result, (200, {"eligible": True, "fee": 3.5}))
        repository.preview_quote.assert_called_once_with(body["rule"], 20.0, 8.0)

    def test_quote_preview_rejects_currency_other_than_company_base(self):
        repository = Mock(); repository.company_currency.return_value = "EUR"
        body = {"rule": {"kind": "FIXED", "currency": "USD", "base_fee": 2},
                "subtotal": 20, "distance_km": 0}
        with self.assertRaises(HttpError) as raised:
            _request(event("POST", body=body,
                           path=f"/v1/companies/{COMPANY}/delivery-methods/quote-preview"), repository)
        self.assertEqual(raised.exception.code, "invalid_request")

    def test_update_requires_version_and_change(self):
        with self.assertRaises(HttpError):
            _request(event("PATCH", METHOD, {"version": 1}), Mock())

    def test_archive_requires_reason_and_preserves_contract(self):
        repository = Mock(); repository.archive.return_value = {"id": METHOD, "archived_at": "2026-11-24T00:00:00Z"}
        result = _request(event("POST", METHOD, {"version": 2, "reason": "Método sustituido"},
                                f"/v1/companies/{COMPANY}/delivery-methods/{METHOD}/archive"), repository)
        self.assertEqual(result[0], 200)
        repository.archive.assert_called_once_with(COMPANY, METHOD, {"version": 2, "reason": "Método sustituido"})

    def test_restore_requires_reason_and_preserves_contract(self):
        repository = Mock(); repository.restore.return_value = {"id": METHOD, "active": False, "archived_at": None}
        result = _request(event("POST", METHOD, {"version": 3, "reason": "Revisión operativa"},
                                f"/v1/companies/{COMPANY}/delivery-methods/{METHOD}/restore"), repository)
        self.assertEqual(result[1]["active"], False)
        repository.restore.assert_called_once_with(COMPANY, METHOD, {"version": 3, "reason": "Revisión operativa"})

    def test_binds_only_an_attested_provider_reference(self):
        repository = Mock(); repository.bind_provider.return_value = {
            "id": METHOD, "active": False,
            "provider_binding": {"provider_code": "CTT_EXPRESSO", "status": "CONNECTED"}}
        payload = {"version": 4, "provider_code": "CTT_EXPRESSO",
                   "connection_ref": "nexus-connection-reference"}
        result = _request(event("POST", METHOD, payload,
                                f"/v1/companies/{COMPANY}/delivery-methods/{METHOD}/provider-binding"), repository)
        self.assertFalse(result[1]["active"])
        repository.bind_provider.assert_called_once_with(COMPANY, METHOD, payload)

    def test_rejects_provider_binding_with_extra_fields(self):
        payload = {"version": 4, "provider_code": "CTT_EXPRESSO",
                   "connection_ref": "nexus-connection-reference", "secret": "forbidden"}
        with self.assertRaises(HttpError):
            _request(event("POST", METHOD, payload,
                           f"/v1/companies/{COMPANY}/delivery-methods/{METHOD}/provider-binding"), Mock())

    def test_lists_store_methods(self):
        repository = Mock(); repository.store_methods.return_value = []
        result = _request(event(store=STORE), repository)
        self.assertEqual(result, (200, {"items": []}))
        repository.store_methods.assert_called_once_with(COMPANY, STORE)

    def test_saves_store_methods(self):
        repository = Mock(); repository.save_store_methods.return_value = []
        items = [{"method_id": METHOD, "node_id": NODE, "enabled": True,
                  "position": 10, "default": True, "configuration": {}}]
        result = _request(event("PUT", body={"items": items}, store=STORE), repository)
        self.assertEqual(result[0], 200)

    def test_rejects_two_store_payload_keys(self):
        with self.assertRaises(HttpError):
            _request(event("PUT", body={"items": [], "extra": True}, store=STORE), Mock())


if __name__ == "__main__":
    unittest.main()
