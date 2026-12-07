class DeliveryMethodsRepository:
    def __init__(self, connection):
        self.connection = connection

    def company_currency(self, company_id):
        row = self.connection.execute(
            "SELECT transporte.moneda_base_empresa(%s::uuid) currency",
            (company_id,),
        ).fetchone()
        return row["currency"] if row else None

    def list(self, company_id, active, status, limit):
        return self.connection.execute(
            "SELECT transporte.metodos_entrega_leer_v2(%s::uuid,NULL::uuid,%s::boolean,%s::text,%s::integer) value",
            (company_id, active, status, limit),
        ).fetchone()["value"]

    def get(self, company_id, method_id):
        return self.connection.execute(
            "SELECT transporte.metodos_entrega_leer(%s::uuid,%s::uuid,NULL::boolean,1::integer) value",
            (company_id, method_id),
        ).fetchone()["value"]

    def create(self, company_id, payload, idempotency_key):
        return self.connection.execute(
            "SELECT transporte.metodo_entrega_crear(%s,%s,%s,%s,%s,%s) value",
            (company_id, payload["type"], payload["name"], payload.get("description"),
             payload.get("configuration", {}), idempotency_key),
        ).fetchone()["value"]

    def update(self, company_id, method_id, payload):
        changes = {key: value for key, value in payload.items() if key != "version"}
        return self.connection.execute(
            "SELECT transporte.metodo_entrega_actualizar(%s,%s,%s,%s) value",
            (company_id, method_id, payload["version"], changes),
        ).fetchone()["value"]

    def archive(self, company_id, method_id, payload):
        return self.connection.execute(
            "SELECT transporte.metodo_entrega_archivar(%s,%s,%s,%s) value",
            (company_id, method_id, payload["version"], payload["reason"]),
        ).fetchone()["value"]

    def restore(self, company_id, method_id, payload):
        return self.connection.execute(
            "SELECT transporte.metodo_entrega_restaurar(%s,%s,%s,%s) value",
            (company_id, method_id, payload["version"], payload["reason"]),
        ).fetchone()["value"]

    def bind_provider(self, company_id, method_id, payload):
        return self.connection.execute(
            "SELECT transporte.metodo_entrega_vincular_proveedor(%s,%s,%s,%s,%s) value",
            (company_id, method_id, payload["version"], payload["provider_code"],
             payload["connection_ref"]),
        ).fetchone()["value"]

    def store_methods(self, company_id, store_id):
        return self.connection.execute(
            "SELECT ventas_digitales.tienda_metodos_entrega_leer(%s::uuid,%s::uuid) value",
            (company_id, store_id),
        ).fetchone()["value"]

    def save_store_methods(self, company_id, store_id, items):
        return self.connection.execute(
            "SELECT ventas_digitales.tienda_metodos_entrega_guardar(%s::uuid,%s::uuid,%s::jsonb) value",
            (company_id, store_id, items),
        ).fetchone()["value"]

    def preview_quote(self, rule, subtotal, distance):
        return self.connection.execute(
            "SELECT transporte.tarifa_entrega_calcular(%s::jsonb,%s::numeric,%s::numeric) value",
            (rule, subtotal, distance),
        ).fetchone()["value"]
