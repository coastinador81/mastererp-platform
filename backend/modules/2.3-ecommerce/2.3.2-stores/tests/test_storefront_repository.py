from unittest import TestCase
from uuid import uuid4

from ecommerce_api.dynamo_public import PublicEcommerceProjection
from ecommerce_api.storefront_repository import StorefrontRepository
from test_dynamo_customer import ACTOR, CUSTOMER, MemoryStore


class StorefrontRepositoryTests(TestCase):
    def setUp(self):
        self.storage = MemoryStore()
        self.storage.rows['ventas_digitales.tiendas'][0]['id'] = str(uuid4())

    def buyer(self, actor):
        return StorefrontRepository(PublicEcommerceProjection(self.storage), actor, str(uuid4()), None)

    def test_registration_reuses_imported_and_new_buyers(self):
        claims = {'email':'buyer@example.invalid', 'name':'Buyer'}
        domain = 'salascorreia.pt'
        self.assertEqual(self.buyer(ACTOR).register_identity(claims, domain),
                         {'customer_id': CUSTOMER, 'created': False})
        buyer = self.buyer(str(uuid4()))
        result = buyer.register_identity(claims, domain)
        self.assertTrue(result['created'])
        self.assertEqual(buyer.register_identity(claims, domain),
                         {'customer_id': result['customer_id'], 'created': False})
        self.assertEqual(buyer.customer_read(claims, domain, 'profile')['name'], 'Buyer')
        self.assertEqual(len(self.storage.commits), 1)

    def test_saved_payment_methods_are_customer_scoped(self):
        row = {'cliente_id':CUSTOMER, 'metodo':'mobile', 'banco_codigo':'0102', 'documento':'V12345',
               'actualizado_en':'2026-12-15T10:00:00Z'}
        self.storage.rows['ventas_digitales.cliente_metodos_pago'] = [row, {**row, 'cliente_id':str(uuid4())}]
        methods = self.buyer(ACTOR).payment_methods({}, 'salascorreia.pt')
        self.assertEqual(len(methods), 1)
        self.assertEqual(methods[0]['bankCode'], '0102')
