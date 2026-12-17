from decimal import Decimal

class EcommerceRepository:
    def __init__(self, connection):
        self.connection = connection

    def list(self, company_id, limit):
        stores = self.connection.execute("SELECT ventas_digitales.tiendas_leer(%s,NULL,%s) value", (company_id, limit)).fetchone()["value"]
        profile = self.company_profile(company_id)
        return [{**store, "company_profile": profile} for store in stores]

    def get(self, company_id, store_id):
        store = self.connection.execute("SELECT ventas_digitales.tiendas_leer(%s,%s,1) value", (company_id, store_id)).fetchone()["value"]
        return {**store, "company_profile": self.company_profile(company_id)}

    def selected_store(self, company_id):
        row = self.connection.execute(
            "SELECT ventas_digitales.tienda_preferencia_actual(%s::uuid) value", (company_id,)
        ).fetchone()
        return row["value"]

    def select_store(self, company_id, store_id):
        row = self.connection.execute(
            "SELECT ventas_digitales.tienda_preferencia_guardar(%s::uuid,%s::uuid) value",
            (company_id, store_id),
        ).fetchone()
        return row["value"]

    def company_profile(self, company_id):
        return self.connection.execute(
            "SELECT organizacion.company_fiscal_profile_read(%s) value", (company_id,)
        ).fetchone()["value"]

    def update_company_profile(self, company_id, profile):
        return self.connection.execute(
            "SELECT organizacion.company_fiscal_profile_update(%s,%s) value",
            (company_id, profile),
        ).fetchone()["value"]

    def configure(self, company_id, store_id, payload):
        if payload.get("company_profile") is not None:
            self.connection.execute(
                "SELECT organizacion.company_fiscal_profile_update(%s,%s) value",
                (company_id, payload["company_profile"]),
            )
        store = self.connection.execute(
            "SELECT ventas_digitales.tienda_configurar(%s,%s,%s,%s,%s,%s,%s) value",
            (company_id, store_id, payload.get("node_id"), payload.get("domain"), payload.get("name"), payload.get("version"), payload.get("changes", {})),
        ).fetchone()["value"]
        return {**store, "company_profile": self.company_profile(company_id)}

    def delete_draft(self, company_id, store_id, version, confirmation):
        return self.connection.execute(
            "SELECT ventas_digitales.tienda_borrador_eliminar(%s::uuid,%s::uuid,%s,%s) value",
            (company_id, store_id, version, confirmation),
        ).fetchone()["value"]

    def domains(self, company_id, store_id):
        return self.connection.execute(
            "SELECT ventas_digitales.tienda_dominios_leer(%s::uuid,%s::uuid) value",
            (company_id, store_id),
        ).fetchone()["value"]

    def request_domain(self, company_id, store_id, domain, domain_type, version):
        return self.connection.execute(
            "SELECT ventas_digitales.tienda_dominio_solicitar(%s::uuid,%s::uuid,%s,%s,%s) value",
            (company_id, store_id, domain, domain_type, version),
        ).fetchone()["value"]

    def payment_providers(self, company_id):
        return self.connection.execute(
            "SELECT ventas_digitales.proveedores_pago_publicables(%s) value", (company_id,)
        ).fetchone()["value"]

    def public_catalog(self, domain, limit, node_id=None, offset=0):
        catalog = self.connection.execute("SELECT ventas_digitales.catalogo_publico(%s,%s,%s,%s) value", (domain, limit, node_id, offset)).fetchone()["value"]
        configuration = (catalog.get("store") or {}).get("configuration") or {}
        if configuration.get("paymentProviders", {}).get("paypal", {}).get("enabled") is True:
            enabled = self.connection.execute("SELECT ventas_digitales.paypal_publico(%s) value", (domain,)).fetchone()["value"]
            configuration["paymentProviders"]["paypal"] = {"enabled": enabled is True, "methods": {"paypal": enabled is True}}
        currency = ((catalog.get("store") or {}).get("configuration") or {}).get("currency")
        payments = configuration.get("payments") or {}
        needs_ves_rate = currency == "VES" or (currency == "USD" and (
            payments.get("pago-movil") is True or payments.get("transferencia") is True
        ))
        rate = self.current_exchange_rate() if needs_ves_rate else None
        if rate:
            catalog.setdefault("store", {}).setdefault("configuration", {})["exchangeRate"] = rate
        return catalog

    def public_delivery_methods(self, domain, node_id):
        return self.connection.execute(
            "SELECT ventas_digitales.metodos_entrega_publicos(%s,%s::uuid) value",
            (domain, node_id),
        ).fetchone()["value"]

    def delivery_quote(self, domain, node_id, method_id, subtotal, delivery):
        return self.connection.execute(
            "SELECT ventas_digitales.metodo_entrega_cotizar(%s::text,%s::uuid,%s::uuid,%s::numeric,%s::jsonb) value",
            (domain, node_id, method_id, subtotal, delivery),
        ).fetchone()["value"]

    def current_exchange_rate(self):
        return self.connection.execute("SELECT catalogo.tasa_cambio_actual('USD','VES') value").fetchone()["value"]

    def save_exchange_rate(self, rate):
        return self.connection.execute(
            "SELECT catalogo.tasa_cambio_guardar(%s,%s,%s,%s,%s) value",
            ("USD", "VES", rate["rate"], rate["effectiveDate"], rate["source"]),
        ).fetchone()["value"]

    def published_exchange_rate(self, domain, node_id):
        catalog = self.public_catalog(domain, 1, node_id)
        return ((catalog.get("store") or {}).get("configuration") or {}).get("exchangeRate")

    def create_invitation(self, company_id, store_id, customer_id, token_hash, expires_at):
        return self.connection.execute(
            "SELECT ventas_digitales.cliente_invitacion_crear(%s,%s,%s,%s,%s) value",
            (company_id, store_id, customer_id, token_hash, expires_at),
        ).fetchone()["value"]

    def claim_identity(self, claims, token):
        return self.connection.execute(
            "SELECT ventas_digitales.cliente_identidad_reclamar(%s,%s,%s,%s,%s) value",
            (claims["iss"], claims["sub"], claims["email"], claims.get("name") or claims["email"], token),
        ).fetchone()["value"]

    def register_identity(self, claims, domain):
        self.connection.execute(
            "SELECT set_config('app.current_operation', %s, true)",
            ("digital_sales.storefront.identity.register",),
        )
        return self.connection.execute(
            "SELECT ventas_digitales.cliente_identidad_registrar(%s,%s,%s,%s,%s) value",
            (claims["iss"], claims["sub"], claims["email"], claims.get("name") or claims["email"], domain),
        ).fetchone()["value"]

    def payment_configuration(self, domain, node_id):
        return self.connection.execute(
            "SELECT ventas_digitales.catalogo_publico(%s,1,%s::uuid)->'store'->'configuration' value",
            (domain,node_id),
        ).fetchone()["value"] or {}

    def checkout(self, claims, payload, idempotency_key):
        payment = {"method": payload["payment_method"], "reference": payload.get("payment_reference")}
        if payload.get("_generic_transfer"):
            payment["format"] = "bank-transfer-v2"
        if payload["payment_method"] == "custom":
            payment["methodId"] = payload.get("payment_method_id")
            if payload.get("payment_fields"):
                payment["fields"] = payload["payment_fields"]
        result = self.connection.execute(
            "SELECT ventas_digitales.checkout_metodo_entrega_crear(%s,%s,%s,%s,%s,%s::uuid,%s,%s,%s::uuid) value",
            (claims["iss"], claims["sub"], payload["domain"], payload["items"], payload["delivery"],
             payload["delivery_method_id"], payment, idempotency_key, payload["node_id"]),
        ).fetchone()["value"]
        if payload["payment_method"] in ("mobile", "transfer") and payload.get("_exchange_rate"):
            rate = payload["_exchange_rate"]
            total = Decimal(str(result["total"]))
            declaration = {"payer": payload["_payer"], "paymentDate": rate["effectiveDate"],
                           "amountUSD": str(total), "amountVES": str((total * Decimal(rate["rate"])).quantize(Decimal("0.01"))),
                           "exchangeRate": rate["rate"], "exchangeRateSource": rate["source"],
                           "exchangeRateEffectiveDate": rate["effectiveDate"]}
            self.connection.execute(
                "SELECT ventas_digitales.pago_declaracion_registrar(%s::uuid,%s::jsonb)",
                (result["id"], declaration),
            )
        return result

    def customer_read(self, claims, domain, section, item_id=None, limit=25):
        return self.connection.execute(
            "SELECT ventas_digitales.cliente_portal_leer(%s,%s,%s,%s,%s,%s) value",
            (claims["iss"], claims["sub"], domain, section, item_id, limit),
        ).fetchone()["value"]

    def report_customer_payment(self, claims, domain, order_id, version, reference, bank, key):
        return self.connection.execute(
            "SELECT ventas_digitales.cliente_pago_reportar(%s,%s,%s,%s::uuid,%s,%s,%s,%s) value",
            (claims["iss"], claims["sub"], domain, order_id, version, reference, bank, key),
        ).fetchone()["value"]

    def phone_countries(self):
        from .phone import phone_countries
        return phone_countries(self.connection)

    def update_profile(self, claims, domain, payload):
        return self.connection.execute(
            "SELECT ventas_digitales.cliente_perfil_actualizar(%s,%s,%s,%s,%s,%s,%s) value",
            (claims["iss"], claims["sub"], domain, payload["name"], payload["phone"],
             payload["birthDate"], payload.get("photoUrl")),
        ).fetchone()["value"]

    def save_address(self, claims, domain, payload, address_id=None):
        return self.connection.execute(
            "SELECT ventas_digitales.cliente_direccion_guardar(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s::numeric,%s::numeric,%s,%s) value",
            (claims["iss"], claims["sub"], domain, address_id, payload.get("label"),
             payload.get("address"), payload.get("zone"), payload.get("unit"), payload.get("reference"),
             payload.get("latitude"), payload.get("longitude"), payload.get("default", False), payload.get("version")),
        ).fetchone()["value"]

    def save_payment_method(self, claims, domain, method, payer):
        return self.connection.execute(
            "SELECT ventas_digitales.cliente_metodo_pago_guardar(%s,%s,%s,%s,%s,%s,%s,%s) value",
            (claims["iss"], claims["sub"], domain, method, payer["bankCode"], payer["document"],
             payer.get("phone"), payer.get("holder")),
        ).fetchone()["value"]

    def payment_methods(self, claims, domain):
        return self.connection.execute(
            "SELECT ventas_digitales.cliente_metodos_pago_leer(%s,%s,%s) value",
            (claims["iss"], claims["sub"], domain),
        ).fetchone()["value"]
