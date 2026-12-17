import json
import unittest
from unittest.mock import Mock

from orders_api.handler import HttpError, _operation, _request, _sql_error, _verified_claims


class OrdersApiTests(unittest.TestCase):
    def event(self, method="GET", order_id=None, body=None, path="/v1/companies/c/orders"):
        params = {"company_id": "10000000-0000-0000-0000-000000000001"}
        if order_id:
            params["order_id"] = order_id
        return {"requestContext": {"http": {"method": method, "path": path}}, "pathParameters": params,
                "headers": {"Idempotency-Key": "key-1"}, "body": json.dumps(body or {})}

    def test_lists_orders(self):
        repo = Mock(); repo.list.return_value = {"items": [{"id": "one"}], "next_cursor": None}
        status, result = _request(self.event(), repo)
        self.assertEqual((status, result), (200, {"items": [{"id": "one"}], "next_cursor": None}))

    def test_list_forwards_valid_node_filter(self):
        node_id = "20000000-0000-0000-0000-000000000001"
        event = self.event()
        event["queryStringParameters"] = {"node_id": node_id}
        repo = Mock(); repo.list.return_value = {"items": [], "next_cursor": None}
        _request(event, repo)
        self.assertEqual(repo.list.call_args.args[1]["node_id"], node_id)

    def test_list_rejects_invalid_node_filter(self):
        event = self.event()
        event["queryStringParameters"] = {"node_id": "not-a-uuid"}
        with self.assertRaises(ValueError):
            _request(event, Mock())

    def test_list_uses_read_operation(self):
        self.assertEqual(_operation(self.event("GET")), "operations.orders.read")

    def test_return_receipt_uses_inventory_operation(self):
        path = "/v1/companies/c/orders/o/returns/r/receipt"
        self.assertEqual(_operation(self.event("POST", path=path)), "catalog.inventory.returns.receive")

    def test_bulk_transition_is_one_repository_command(self):
        order_id = "20000000-0000-0000-0000-000000000001"
        repo = Mock(); repo.bulk_transition.return_value = [{"id": order_id, "status": "CANCELLED"}]
        body = {"orders": [{"id": order_id, "version": 2}], "status": "CANCELLED", "reason": "CUSTOMER_REQUEST"}
        status, result = _request(self.event("POST", body=body, path="/v1/companies/c/orders/bulk-transitions"), repo)
        self.assertEqual(status, 200)
        self.assertEqual(result["items"][0]["status"], "CANCELLED")
        repo.bulk_transition.assert_called_once()

    def test_create_requires_inventory_reservation(self):
        with self.assertRaises(HttpError) as caught:
            _request(self.event("POST", body={}), Mock())
        self.assertEqual(caught.exception.status, 400)

    def test_creates_idempotently(self):
        payload = {key: {} for key in ("customer_snapshot", "delivery_snapshot", "payment_snapshot")}
        payload.update({"branch_id": "b", "customer_id": "c", "currency": "USD", "items": [{}],
                        "delivery_window_ref": "slot", "delivery_method": "realtime",
                        "inventory_reservation_ref": "reservation"})
        repo = Mock(); repo.create.return_value = {"id": "order"}
        status, result = _request(self.event("POST", body=payload), repo)
        self.assertEqual((status, result), (201, {"id": "order"}))
        repo.create.assert_called_once()

    def test_transition_requires_optimistic_version(self):
        order_id = "20000000-0000-0000-0000-000000000001"
        with self.assertRaises(HttpError):
            _request(self.event("POST", order_id, {"status": "CONFIRMED"}, f"/v1/companies/c/orders/{order_id}/transitions"), Mock())

    def test_creates_persistent_note_idempotently(self):
        order_id = "20000000-0000-0000-0000-000000000001"
        repo = Mock(); repo.add_note.return_value = {"id": "note", "note": "Llamar al llegar"}
        path = f"/v1/companies/c/orders/{order_id}/notes"
        status, result = _request(self.event("POST", order_id, {"note": "  Llamar al llegar  "}, path), repo)
        self.assertEqual((status, result), (201, {"id": "note", "note": "Llamar al llegar"}))
        repo.add_note.assert_called_once_with(
            "10000000-0000-0000-0000-000000000001", order_id, "  Llamar al llegar  ", "key-1"
        )

    def test_corrects_historical_address_with_version_and_reason(self):
        order_id = "20000000-0000-0000-0000-000000000001"
        payload = {"version": 4, "address": "Av. Principal 123", "latitude": 10.48,
                   "longitude": -66.9, "reason": "Dirección histórica incompleta"}
        repo = Mock(); repo.correct_address.return_value = {"id": order_id, "version": 5}
        path = f"/v1/companies/c/orders/{order_id}/address-corrections"
        status, result = _request(self.event("POST", order_id, payload, path), repo)
        self.assertEqual((status, result["version"]), (200, 5))
        repo.correct_address.assert_called_once_with(
            "10000000-0000-0000-0000-000000000001", order_id, payload
        )

    def test_address_correction_rejects_missing_coordinates(self):
        order_id = "20000000-0000-0000-0000-000000000001"
        payload = {"version": 1, "address": "Av. Principal", "reason": "Corrección"}
        path = f"/v1/companies/c/orders/{order_id}/address-corrections"
        with self.assertRaises(HttpError) as caught:
            _request(self.event("POST", order_id, payload, path), Mock())
        self.assertEqual(caught.exception.status, 400)

    def test_completes_ready_pickup_with_recipient_evidence(self):
        order_id = "20000000-0000-0000-0000-000000000001"
        payload = {"version": 4, "received_by": "Andrea Madriz", "document_hint": "***4567"}
        repo = Mock(); repo.complete_pickup.return_value = {"id": order_id, "status": "DELIVERED"}
        path = f"/v1/companies/c/orders/{order_id}/pickup-completion"
        status, result = _request(self.event("POST", order_id, payload, path), repo)
        self.assertEqual((status, result["status"]), (200, "DELIVERED"))
        repo.complete_pickup.assert_called_once_with(
            "10000000-0000-0000-0000-000000000001", order_id, 4,
            {"received_by": "Andrea Madriz", "document_hint": "***4567"})
        self.assertEqual(_operation(self.event("POST", order_id, payload, path)),
                         "operations.orders.pickup.complete")

    def test_pickup_completion_rejects_missing_recipient(self):
        order_id = "20000000-0000-0000-0000-000000000001"
        path = f"/v1/companies/c/orders/{order_id}/pickup-completion"
        with self.assertRaises(HttpError):
            _request(self.event("POST", order_id,
                                {"version": 1, "received_by": "", "document_hint": ""}, path), Mock())

    def test_requests_an_internal_return(self):
        order_id = "20000000-0000-0000-0000-000000000001"
        payload = {"items": [{"order_item_id": "30000000-0000-0000-0000-000000000001", "quantity": 1}],
                   "reason": "Producto defectuoso"}
        repo = Mock(); repo.request_return.return_value = {"status": "REQUESTED"}
        path = f"/v1/companies/c/orders/{order_id}/returns"
        status, result = _request(self.event("POST", order_id, payload, path), repo)
        self.assertEqual((status, result["status"]), (201, "REQUESTED"))
        repo.request_return.assert_called_once_with(
            "10000000-0000-0000-0000-000000000001", order_id, payload, "key-1"
        )

    def test_return_settlement_requires_both_finance_references(self):
        order_id = "20000000-0000-0000-0000-000000000001"
        return_id = "30000000-0000-0000-0000-000000000001"
        event = self.event("POST", order_id, {"version": 3, "refund_reference": "REF-1", "detail": "Procesado"},
                           f"/v1/companies/c/orders/{order_id}/returns/{return_id}/settlement")
        event["pathParameters"]["return_id"] = return_id
        with self.assertRaises(HttpError) as caught:
            _request(event, Mock())
        self.assertEqual(caught.exception.status, 400)

    def test_note_requires_content_and_idempotency_key(self):
        order_id = "20000000-0000-0000-0000-000000000001"
        event = self.event("POST", order_id, {"note": " "}, f"/v1/companies/c/orders/{order_id}/notes")
        event["headers"] = {}
        with self.assertRaises(HttpError) as caught:
            _request(event, Mock())
        self.assertEqual(caught.exception.status, 400)

    def test_maps_database_errors_without_leaking_details(self):
        error = RuntimeError("secret SQL detail")
        error.sqlstate = "40001"
        mapped = _sql_error(error)
        self.assertEqual((mapped.status, mapped.code), (409, "stale_version"))
        self.assertNotIn("secret", mapped.message)

    def test_requires_gateway_verified_claims(self):
        with self.assertRaises(HttpError) as caught:
            _verified_claims({"headers": {"Authorization": "Bearer untrusted"}})
        self.assertEqual(caught.exception.status, 401)

    def test_accepts_gateway_verified_claims(self):
        event = {"requestContext": {"authorizer": {"jwt": {"claims": {"iss": "issuer", "sub": "subject"}}}}}
        self.assertEqual(_verified_claims(event)["sub"], "subject")

    def test_manual_review_requires_explicit_evidence_and_idempotency(self):
        order_id='20000000-0000-0000-0000-000000000001'
        body={'version':1,'status':'CONFIRMED','reason':'PAYMENT_VALIDATED','payment_review':True,'detail':'Bank receipt checked'}
        repo=Mock();repo.transition.return_value={'status':'CONFIRMED'}
        event=self.event('POST',order_id,body,f'/v1/companies/c/orders/{order_id}/transitions')
        self.assertEqual(_request(event,repo)[0],200)
        self.assertTrue(repo.transition.call_args.args[2]['payment_review'])
        for patch in [{'detail':''},{'status':'READY'},{'payment_review':'true'},{'reason':'MANUAL_OPERATION'}]:
            with self.subTest(patch=patch),self.assertRaises(HttpError):
                _request(self.event('POST',order_id,{**body,**patch},event['requestContext']['http']['path']),Mock())
        event['headers']={}
        with self.assertRaises(HttpError):
            _request(event,Mock())


if __name__ == "__main__":
    unittest.main()
