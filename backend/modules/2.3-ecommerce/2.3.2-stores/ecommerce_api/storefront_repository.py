"""Authenticated storefront operations scoped to a verified buyer and domain."""
from standard_serverless.delivery import DeliveryPlanner
from standard_serverless.store import StorageNotActive
from standard_serverless.timestamps import parse_instant
from .dynamo_registration import register_customer
from .dynamo_checkout import CheckoutService
from .dynamo_customer import CustomerPortalService
from .phone import phone_countries


class StorefrontRepository(CustomerPortalService):
    def __init__(self, projection, actor, correlation_id, control_plane):
        super().__init__(projection.storage, lambda _: actor, correlation_id)
        self.projection = projection
        self.control_plane = control_plane
        self.orders = CheckoutService(self.storage, self, DeliveryPlanner(self.storage))

    def register_identity(self, claims, domain):
        return register_customer(self, str(self.resolve_actor(claims)), claims.get('name') or claims['email'], domain)

    def checkout(self, claims, payload, key):
        return self.orders.checkout(claims, payload, key)

    def phone_countries(self):
        return phone_countries(self.control_plane)

    def payment_configuration(self, domain, node_id):
        return self.projection.store(domain)['configuracion']

    def published_exchange_rate(self, domain, node_id):
        raise StorageNotActive('Operational exchange rate unavailable')

    def payment_methods(self, claims, domain):
        _, customer = self.context(claims, domain)
        rows = [row for row in self.storage.query('ventas_digitales.cliente_metodos_pago')
                if row['cliente_id'] == customer]
        rows.sort(key=lambda row: parse_instant(row['actualizado_en']), reverse=True)
        return [{'method': row['metodo'], 'bankCode': row['banco_codigo'], 'document': row['documento'],
                 'phone': row.get('telefono'), 'holder': row.get('titular'), 'updatedAt': row['actualizado_en']}
                for row in rows]
