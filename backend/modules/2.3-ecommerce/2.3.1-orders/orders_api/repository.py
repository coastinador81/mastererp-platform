"""Only controlled PostgreSQL functions are exposed to the Orders adapter."""
from __future__ import annotations
from typing import Any

from tenant_security.http import HttpError


class OrdersRepository:
    def __init__(self, connection):
        self.connection = connection

    def list(self, company_id: str, filters: dict[str, Any], limit: int) -> dict[str, Any]:
        row = self.connection.execute(
            """SELECT operaciones.pedidos_listar(
            %s::uuid,%s,%s,%s,%s::integer,%s::date,%s::date,%s::boolean,%s::timestamptz,%s::uuid,%s::uuid) AS value""",
            (company_id, filters.get("status"), filters.get("query"), filters.get("payment"), limit,
             filters.get("date_from"), filters.get("date_to"), filters.get("ascending", False),
             filters.get("after"), filters.get("after_id"), filters.get("node_id")),
        ).fetchone()
        return row["value"]

    def bulk_transition(self, company_id: str, orders: list[dict[str, Any]], payload: dict[str, Any]) -> list[dict[str, Any]]:
        results = []
        for order in orders:
            command = {**payload, "version": order["version"], "_idempotency_key": None}
            results.append(self.transition(company_id, order["id"], command))
        return results

    def get(self, company_id: str, order_id: str) -> dict[str, Any]:
        row = self.connection.execute(
            "SELECT operaciones.pedidos_leer(%s::uuid,%s::uuid,NULL,1,NULL,NULL) AS value",
            (company_id, order_id),
        ).fetchone()
        result = row["value"]
        result["delivery_method_snapshot"] = self.connection.execute(
            "SELECT operaciones.pedido_metodo_entrega_leer(%s::uuid,%s::uuid) AS value",
            (company_id, order_id),
        ).fetchone()["value"]
        result["notes"] = self.connection.execute(
            "SELECT operaciones.pedido_notas_leer(%s::uuid,%s::uuid) AS value", (company_id, order_id)
        ).fetchone()["value"]
        result["payment_review"] = self.connection.execute(
            "SELECT ventas_digitales.pago_manual_revision_contexto(%s::uuid,%s::uuid) AS value",
            (company_id, order_id),
        ).fetchone()["value"]
        if result.get("status") in ("READY", "CANCELLED") and any(
            event.get("reason") in ("DELIVERY_FAILED", "FAILED_DELIVERY_RETURN_RECEIVED")
            for event in result.get("history", [])
        ):
            result["failed_delivery_return"] = self.connection.execute(
                "SELECT operaciones.retorno_entrega_fallida_leer(%s::uuid,%s::uuid) AS value",
                (company_id, order_id),
            ).fetchone()["value"]
        return result

    def add_note(self, company_id: str, order_id: str, note: str, idempotency_key: str) -> dict[str, Any]:
        return self.connection.execute(
            "SELECT operaciones.pedido_nota_crear(%s::uuid,%s::uuid,%s::text,%s::varchar) AS value",
            (company_id, order_id, note, idempotency_key),
        ).fetchone()["value"]

    def correct_address(self, company_id: str, order_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        return self.connection.execute(
            """SELECT operaciones.pedido_direccion_corregir(
            %s::uuid,%s::uuid,%s::bigint,%s::text,%s::numeric,%s::numeric,%s::text) AS value""",
            (company_id, order_id, payload["version"], payload["address"],
             payload["latitude"], payload["longitude"], payload["reason"]),
        ).fetchone()["value"]

    def complete_pickup(self, company_id: str, order_id: str, version: int,
                        evidence: dict[str, Any]) -> dict[str, Any]:
        return self.connection.execute(
            """SELECT operaciones.pedido_pickup_entregar(
            %s::uuid,%s::uuid,%s::bigint,%s::jsonb) AS value""",
            (company_id, order_id, version, evidence),
        ).fetchone()["value"]

    def returns(self, company_id: str, order_id: str) -> list[dict[str, Any]]:
        return self.connection.execute(
            "SELECT operaciones.devoluciones_leer(%s::uuid,%s::uuid,NULL) AS value", (company_id, order_id)
        ).fetchone()["value"]

    def request_return(self, company_id: str, order_id: str, payload: dict[str, Any], key: str) -> dict[str, Any]:
        return self.connection.execute(
            "SELECT operaciones.devolucion_solicitar(%s::uuid,%s::uuid,%s::jsonb,%s::text,%s::varchar) AS value",
            (company_id, order_id, payload["items"], payload["reason"], key),
        ).fetchone()["value"]

    def decide_return(self, company_id: str, return_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        return self.connection.execute(
            "SELECT operaciones.devolucion_decidir(%s::uuid,%s::uuid,%s::bigint,%s::text,%s::text) AS value",
            (company_id, return_id, payload["version"], payload["decision"], payload["detail"]),
        ).fetchone()["value"]

    def receive_return(self, company_id: str, return_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        return self.connection.execute(
            "SELECT operaciones.devolucion_recibir(%s::uuid,%s::uuid,%s::bigint,%s::uuid,%s::jsonb,%s::text) AS value",
            (company_id, return_id, payload["version"], payload["node_id"], payload["items"], payload["detail"]),
        ).fetchone()["value"]

    def settle_return(self, company_id: str, return_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        return self.connection.execute(
            "SELECT operaciones.devolucion_completar(%s::uuid,%s::uuid,%s::bigint,%s::text,%s::text,%s::text) AS value",
            (company_id, return_id, payload["version"], payload["refund_reference"],
             payload["credit_note_reference"], payload["detail"]),
        ).fetchone()["value"]

    def create(self, company_id: str, payload: dict[str, Any], idempotency_key: str) -> dict[str, Any]:
        row = self.connection.execute(
            """SELECT operaciones.pedido_crear(
            %s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) AS value""",
            (company_id, payload["branch_id"], payload["customer_id"], payload["currency"],
             payload["items"], payload["customer_snapshot"], payload["delivery_snapshot"],
             payload["payment_snapshot"], payload["delivery_window_ref"], payload["delivery_method"],
             payload["inventory_reservation_ref"], payload.get("delivery_fee", 0),
             payload.get("external_reference"), idempotency_key),
        ).fetchone()
        return row["value"]

    def _sale_exchange(self, company_id: str, order_id: str, payload: dict[str, Any]) -> tuple:
        fields = ("exchange_rate", "exchange_date", "exchange_source")
        explicit = tuple(payload.get(field) for field in fields)
        if any(value is not None for value in explicit):
            return explicit
        currencies = self.connection.execute(
            """SELECT company->>'base_currency_code' AS base_currency,
                      operaciones.pedidos_leer(%s::uuid,%s::uuid,NULL,1,NULL,NULL)->>'currency' AS order_currency
               FROM jsonb_array_elements(plataforma.current_tenant_company_context()) AS companies(company)
               WHERE company->>'id' = %s AND
                 plataforma.has_current_tenant_capability('erp.finance','administration.sales.write',%s::uuid)""",
            (company_id, order_id, company_id, company_id),
        ).fetchone()
        if not currencies or not currencies["base_currency"] or not currencies["order_currency"]:
            return explicit
        if currencies["base_currency"] == currencies["order_currency"]:
            return explicit
        rate = self.connection.execute(
            "SELECT catalogo.tasa_cambio_actual(%s,%s) AS value",
            (currencies["order_currency"], currencies["base_currency"]),
        ).fetchone()["value"]
        if rate is None:
            raise HttpError(409, "No hay una tasa de cambio registrada para confirmar este pedido.",
                            code="exchange_rate_unavailable")
        return rate["rate"], rate["effectiveDate"], rate["source"]

    def transition(self, company_id: str, order_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        if payload.get("payment_review") is True:
            self.connection.execute(
                "SELECT ventas_digitales.pago_manual_revisar(%s::uuid,%s::uuid,%s::bigint,%s,%s) AS value",
                (company_id, order_id, payload["version"], payload["detail"], payload["_idempotency_key"]),
            )
            return self.get(company_id, order_id)
        if "return_items" in payload:
            self.connection.execute(
                """SELECT operaciones.retorno_entrega_fallida_registrar(
                 %s::uuid,%s::uuid,%s::bigint,%s::jsonb,%s::text,%s::text)""",
                (company_id, order_id, payload["version"], payload["return_items"],
                 payload.get("detail"), payload["_idempotency_key"]),
            )
            return self.get(company_id, order_id)
        if payload["status"] == "CANCELLED":
            self.connection.execute(
                "SELECT set_config('app.current_operation',%s,true)", ("operations.orders.cancel",)
            )
            return self.connection.execute(
                "SELECT operaciones.pedido_cancelar(%s,%s,%s,%s,%s) AS value",
                (company_id, order_id, payload["version"], payload["reason"], payload.get("detail")),
            ).fetchone()["value"]
        if payload["status"] == "CONFIRMED":
            requires_sale = self.connection.execute(
                """SELECT CASE WHEN operaciones.pedido_origen_ecommerce(%s,%s)
                   THEN (plataforma.current_frontend_context()->'modules') ? 'erp.finance'
                   ELSE false END AS value""",
                (company_id, order_id),
            ).fetchone()["value"]
            if requires_sale:
                exchange = self._sale_exchange(company_id, order_id, payload)
                self.connection.execute(
                    """SELECT set_config('app.current_operation',%s,true),
                    set_config('app.sale_confirmation_reason',%s,true),
                    set_config('app.sale_confirmation_detail',%s,true)""",
                    ("administracion.documento.venta.crear", payload.get("reason") or "", payload.get("detail") or ""),
                )
                # Deterministic fallback preserves the existing transition HTTP contract.
                key = payload.get("_idempotency_key") or f"sv:{order_id}:{payload['version']}"
                sale = self.connection.execute(
                    """SELECT administracion.venta_desde_pedido(
                    %s,%s,%s,%s,%s::date,%s::numeric,%s::date,%s) AS value""",
                    (company_id, order_id, payload["version"], key, payload.get("sale_date"), *exchange),
                ).fetchone()["value"]
                self.connection.execute(
                    "SELECT set_config('app.current_operation',%s,true)",
                    ("operations.orders.transition",),
                )
                result = self.get(company_id, order_id)
                result["sale"] = sale
                return result
        row = self.connection.execute(
            "SELECT operaciones.pedido_transicionar(%s,%s,%s,%s,%s,%s) AS value",
            (company_id, order_id, payload["version"], payload["status"],
             payload["reason"], payload.get("detail")),
        ).fetchone()
        return row["value"]
