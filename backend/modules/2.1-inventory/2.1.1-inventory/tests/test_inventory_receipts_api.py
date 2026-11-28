import json, unittest
from unittest.mock import Mock
from inventory_receipts_api.handler import HttpError, _request, _sql_error, _validation, normalize_status

C = "10000000-0000-0000-0000-000000000001"
O = "50000000-0000-0000-0000-000000000001"


def event(method="GET", order=None, body=None, query=None):
    params = {"company_id": C}
    if order:
        params["purchase_order_id"] = order
    return {"requestContext": {"http": {"method": method}}, "pathParameters": params,
            "queryStringParameters": query, "body": json.dumps(body) if body is not None else None}


def order(status="enviada", version=0, **extra):
    return {"id": O, "company_id": C, "clase": "orden_compra", "proveedor_id": "s", "fecha": "2026-11-28",
            "estado": status, "estado_version": version, "lineas": [{"product_id": "p", "cantidad": "1"}], **extra}


class StatusMappingTests(unittest.TestCase):
    def test_masculine_english_and_accents_map_to_feminine(self):
        for raw, expected in {"aprobado": "aprobada", "enviado": "enviada", "completado": "completada",
                              "Tránsito": "transito", "Recepción": "recepcion", "received": "recibida",
                              "draft": "borrador", "completada": "completada"}.items():
            self.assertEqual(normalize_status(raw), expected)
        self.assertIsNone(normalize_status("anulada"))
        self.assertIsNone(normalize_status(None))

    def test_validation_accepts_every_issued_state(self):
        for status in ("enviada", "transito", "recepcion", "recibida", "completada", "aprobada", "aprobado", "enviado"):
            self.assertNotIn("receipt_state_undefined", [r["code"] for r in _validation(order(status))["reasons"]], status)
        self.assertTrue(_validation(order("transito"))["receipt_eligible"])
        self.assertEqual(_validation(order("borrador"))["reasons"][0]["code"], "draft_not_issued")


class ReadTests(unittest.TestCase):
    def test_list_reads_status_and_version_from_purchase_read(self):
        repo = Mock()
        repo.list_orders.return_value = [order("completada", 3)]
        status, body = _request(event(), repo)
        item = body["items"][0]
        self.assertEqual((status, item["status"], item["receipt_status"], item["purchase_status"], item["receipt_version"]),
                         (200, "completada", "completada", "completada", 3))
        repo.get_receipt_state.assert_not_called()

    def test_detail_normalizes_legacy_status(self):
        repo = Mock()
        repo.get_order.return_value = order("enviado", 1)
        self.assertEqual(_request(event(order=O), repo)[1]["item"]["status"], "enviada")


class PatchTests(unittest.TestCase):
    def test_any_state_including_completada_uses_unified_function(self):
        repo = Mock()
        repo.get_order.return_value = order("transito", 2)
        repo.change_status.return_value = order("completada", 3)
        status, body = _request(event("PATCH", O, {"status": "completada", "version": 2}), repo)
        repo.change_status.assert_called_once_with(C, O, "completada", 2)
        self.assertEqual((status, body["item"]["status"], body["item"]["receipt_version"]), (200, "completada", 3))

    def test_masculine_value_and_backward_move_are_accepted(self):
        repo = Mock()
        repo.get_order.return_value = order("completada", 3)
        repo.change_status.return_value = order("enviada", 4)
        _request(event("PATCH", O, {"status": "enviado", "version": 3}), repo)
        repo.change_status.assert_called_once_with(C, O, "enviada", 3)

    def test_draft_order_can_be_moved(self):
        repo = Mock()
        repo.get_order.return_value = order("borrador", 0)
        repo.change_status.return_value = order("recepcion", 1)
        self.assertEqual(_request(event("PATCH", O, {"status": "recepcion", "version": 0}), repo)[1]["item"]["status"], "recepcion")

    def test_invalid_payloads(self):
        for body in ({"status": "anulada", "version": 0}, {"status": "enviada"}, {"status": "enviada", "version": "1"},
                     {"status": "enviada", "version": -1}, {"status": "enviada", "version": 0, "extra": 1}):
            with self.assertRaises(HttpError) as ctx:
                _request(event("PATCH", O, body), Mock())
            self.assertEqual(ctx.exception.status, 400, body)

    def test_non_purchase_order_is_not_found(self):
        repo = Mock()
        repo.get_order.return_value = order(clase="factura")
        with self.assertRaises(HttpError) as ctx:
            _request(event("PATCH", O, {"status": "enviada", "version": 0}), repo)
        self.assertEqual(ctx.exception.status, 404)
        repo.change_status.assert_not_called()

    def test_sql_errors(self):
        def err(code):
            e = Exception(); e.sqlstate = code; return e
        self.assertEqual(_sql_error(err("40001")), (409, "stale_version"))
        self.assertEqual(_sql_error(err("42501")), (403, "forbidden"))
        self.assertEqual(_sql_error(err("P0002")), (404, "not_found"))


if __name__ == "__main__":
    unittest.main()
