"""Unit doubles only; never a fallback for the deployed repository."""
import unittest
from unittest.mock import Mock
from orders_api.repository import HttpError, OrdersRepository


def row(value):
    result = Mock()
    result.fetchone.return_value = {"value": value}
    return result


class SalesRepositoryTests(unittest.TestCase):
    def test_directory_casts_limit_to_canonical_integer_signature(self):
        c = Mock(); c.execute.return_value = row({"items": [], "next_cursor": None})
        OrdersRepository(c).list("company", {"node_id": "node"}, 1)
        self.assertIn("%s::integer", c.execute.call_args.args[0])
        self.assertEqual(c.execute.call_args.args[1][-1], "node")

    def test_ecommerce_confirmation_is_one_controlled_command(self):
        c = Mock()
        c.execute.side_effect = [
            row(True), Mock(**{"fetchone.return_value": None}), Mock(), row({"id": "sale"}), Mock(),
            row({"status": "CONFIRMED"}), row(None), row([]), row(None),
        ]
        result = OrdersRepository(c).transition("company", "order", {"status": "CONFIRMED", "version": 3})
        self.assertEqual(result, {
            "status": "CONFIRMED", "delivery_method_snapshot": None,
            "notes": [], "payment_review": None, "sale": {"id": "sale"},
        })
        calls = c.execute.call_args_list
        self.assertIn("venta_desde_pedido", calls[3].args[0])
        self.assertEqual(calls[3].args[1][3], "sv:order:3")
        self.assertFalse(any("pedido_transicionar" in call.args[0] for call in calls))
        self.assertEqual(calls[4].args[1], ("operations.orders.transition",))

    def test_same_currency_confirmation_needs_no_exchange_lookup(self):
        c = Mock()
        c.execute.side_effect = [
            row(True), Mock(**{"fetchone.return_value": {"base_currency": "EUR", "order_currency": "EUR"}}),
            Mock(), row({"id": "sale"}), Mock(), row({"status": "CONFIRMED"}), row(None), row([]), row(None),
        ]
        OrdersRepository(c).transition("company", "order", {"status": "CONFIRMED", "version": 1})
        self.assertFalse(any("tasa_cambio_actual" in call.args[0] for call in c.execute.call_args_list))
        self.assertEqual(c.execute.call_args_list[3].args[1][-3:], (None, None, None))

    def test_cross_currency_confirmation_uses_registered_exchange(self):
        c = Mock()
        c.execute.side_effect = [
            row(True), Mock(**{"fetchone.return_value": {"base_currency": "VES", "order_currency": "USD"}}),
            row({"rate": 900, "effectiveDate": "2026-12-07", "source": "bcv.today"}),
            Mock(), row({"id": "sale"}), Mock(), row({"status": "CONFIRMED"}), row(None), row([]), row(None),
        ]
        result = OrdersRepository(c).transition("company", "order", {"status": "CONFIRMED", "version": 1})
        self.assertEqual(result["status"], "CONFIRMED")
        self.assertEqual(c.execute.call_args_list[2].args[1], ("USD", "VES"))
        self.assertEqual(c.execute.call_args_list[4].args[1][-3:], (900, "2026-12-07", "bcv.today"))

    def test_cross_currency_confirmation_reports_missing_exchange(self):
        c = Mock()
        c.execute.side_effect = [
            row(True), Mock(**{"fetchone.return_value": {"base_currency": "VES", "order_currency": "USD"}}),
            row(None),
        ]
        with self.assertRaises(HttpError) as caught:
            OrdersRepository(c).transition("company", "order", {"status": "CONFIRMED", "version": 1})
        self.assertEqual(caught.exception.code, "exchange_rate_unavailable")
        self.assertEqual(c.execute.call_count, 3)

    def test_other_origin_keeps_original_transition(self):
        c = Mock()
        c.execute.side_effect = [row(False), row({"status": "CONFIRMED"})]
        result = OrdersRepository(c).transition("company", "order", {"status": "CONFIRMED", "version": 1, "reason": "OK"})
        self.assertEqual(result["status"], "CONFIRMED")
        self.assertIn("pedido_transicionar", c.execute.call_args.args[0])

    def test_ecommerce_without_finance_uses_authorized_order_transition(self):
        c = Mock()
        c.execute.side_effect = [row(False), row({
            "status": "CONFIRMED", "payment_snapshot": {"method": "cash", "status": "PENDING_COLLECTION"},
        })]
        result = OrdersRepository(c).transition(
            "company", "order", {"status": "CONFIRMED", "version": 3, "reason": "MANUAL"}
        )
        self.assertIn("current_frontend_context()->'modules'", c.execute.call_args_list[0].args[0])
        self.assertIn("'erp.finance'", c.execute.call_args_list[0].args[0])
        self.assertIn("pedido_transicionar", c.execute.call_args_list[1].args[0])
        self.assertEqual(result["payment_snapshot"]["status"], "PENDING_COLLECTION")

    def test_database_error_is_not_masked_by_context_reset_in_aborted_transaction(self):
        c = Mock()
        error = RuntimeError("sanitized test")
        error.sqlstate = "42501"
        c.execute.side_effect = [row(True), Mock(**{"fetchone.return_value": None}), Mock(), error]
        with self.assertRaises(RuntimeError) as caught:
            OrdersRepository(c).transition("company", "order", {"status": "CONFIRMED", "version": 1})
        self.assertIs(caught.exception, error)
        self.assertEqual(c.execute.call_count, 4)

    def test_explicit_key_is_forwarded(self):
        c = Mock()
        c.execute.side_effect = [row(True), Mock(**{"fetchone.return_value": None}), Mock(), row({"id": "sale"}), Mock(), row({}), row(None), row([]), row(None)]
        OrdersRepository(c).transition("company", "order", {"status": "CONFIRMED", "version": 2, "_idempotency_key": "explicit"})
        self.assertEqual(c.execute.call_args_list[3].args[1][3], "explicit")

    def test_cancellation_uses_coordinated_database_command(self):
        c = Mock(); c.execute.side_effect = [Mock(), row({"status": "CANCELLED"})]
        result = OrdersRepository(c).transition(
            "company", "order", {"status": "CANCELLED", "version": 2, "reason": "CUSTOMER_REQUEST"}
        )
        self.assertEqual(result["status"], "CANCELLED")
        self.assertIn("pedido_cancelar", c.execute.call_args_list[1].args[0])
        self.assertEqual(c.execute.call_args_list[0].args[1], ("operations.orders.cancel",))

    def test_get_includes_persistent_notes(self):
        c = Mock(); c.execute.side_effect = [row({"id": "order"}), row(None), row([{"id": "note"}]), row(None)]
        self.assertEqual(OrdersRepository(c).get("company", "order")["notes"], [{"id": "note"}])
        self.assertIn("pedido_metodo_entrega_leer", c.execute.call_args_list[1].args[0])
        self.assertIn("%s::uuid,%s::uuid", c.execute.call_args_list[2].args[0])

    def test_note_creation_uses_explicit_database_types(self):
        c = Mock(); c.execute.return_value = row({"id": "note"})
        OrdersRepository(c).add_note("company", "order", "note", "key")
        statement = c.execute.call_args.args[0]
        self.assertIn("%s::uuid,%s::uuid", statement)
        self.assertIn("%s::text,%s::varchar", statement)

    def test_return_request_uses_controlled_function(self):
        c = Mock(); c.execute.return_value = row({"status": "REQUESTED"})
        result = OrdersRepository(c).request_return(
            "company", "order", {"items": [{"order_item_id": "line", "quantity": 1}], "reason": "Defect"}, "key"
        )
        self.assertEqual(result["status"], "REQUESTED")
        self.assertIn("devolucion_solicitar", c.execute.call_args.args[0])
        self.assertIn("%s::jsonb", c.execute.call_args.args[0])

    def test_bulk_transition_runs_every_order_on_the_same_connection(self):
        repository = OrdersRepository(Mock())
        repository.transition = Mock(side_effect=[{"id": "one"}, {"id": "two"}])
        result = repository.bulk_transition("company", [{"id": "one", "version": 1}, {"id": "two", "version": 3}],
                                            {"status": "CANCELLED", "reason": "BULK"})
        self.assertEqual(result, [{"id": "one"}, {"id": "two"}])
        self.assertEqual(repository.transition.call_count, 2)

    def test_explicit_manual_review_uses_authorized_sql_and_never_creates_finance_sale(self):
        c=Mock(); c.execute.return_value=row({})
        repository=OrdersRepository(c); repository.get=Mock(return_value={'status':'CONFIRMED'})
        result=repository.transition('company','order',{'status':'CONFIRMED','version':12,'payment_review':True,'detail':'Bank receipt checked','_idempotency_key':'review-key'})
        self.assertEqual(result['status'],'CONFIRMED')
        self.assertIn('ventas_digitales.pago_manual_revisar',c.execute.call_args.args[0])
        self.assertEqual(c.execute.call_args.args[1],('company','order',12,'Bank receipt checked','review-key'))
        self.assertFalse(any('venta_desde_pedido' in call.args[0] for call in c.execute.call_args_list))
