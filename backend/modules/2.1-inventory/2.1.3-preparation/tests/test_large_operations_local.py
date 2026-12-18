"""Real 100-line checkout and 50-order command over the opt-in journal."""
from copy import deepcopy
from decimal import Decimal
from unittest import TestCase, skipUnless
from uuid import uuid4

from standard_serverless import BoundStore, Mutation, Scope, StorageConflict
from standard_serverless.admin import AdminContext
from standard_serverless.store import wire
from ecommerce_api.dynamo_checkout import CheckoutService
from ecommerce_api.dynamo_customer import CustomerPortalService
from orders_api.dynamo_repository import DynamoOrdersRepository
import test_dynamo_preparation_local as local
from test_dynamo_preparation import TENANT, COMPANY, ACTOR, ORDER


@skipUnless(local.ENDPOINT, 'Requires isolated DynamoDB Local')
class LargeOperationsTests(TestCase):
    def setUp(self):
        local.DynamoLocalPreparationTests.setUp(self)
        self.client.update_item(TableName=self.table, Key=self.marker,
            UpdateExpression='SET storage_protocol=:protocol',
            ExpressionAttributeValues={':protocol': {'S': 'standard-journal-v1'}})
        self.store = BoundStore(self.client, self.table, Scope(TENANT, COMPANY, 1), protocol='standard-journal-v1')

    def fresh(self):
        return BoundStore(self.client, self.table, self.store.scope, protocol='standard-journal-v1')

    def test_fifty_order_bulk_rejects_stale_member_then_commits_every_order(self):
        before = self.store.get('operaciones.pedidos', {'id': ORDER})
        template = {**before, 'estado': 'PENDING', 'numero': 'ORD-FIRST', 'cliente_snapshot': {'name': 'Customer'},
            'cliente_id': str(uuid4()), 'moneda': 'EUR', 'subtotal': Decimal('1.25'), 'total': Decimal('1.25'),
            'tarifa_entrega': Decimal(0), 'creado_en': '2026-12-16T10:00:00Z'}
        changes = [Mutation('operaciones.pedidos', {'id': ORDER}, before, template)]
        for line in self.store.query('operaciones.pedido_lineas'):
            changes.append(Mutation('operaciones.pedido_lineas', {'id': line['id']}, line,
                {**line, 'producto_nombre': 'Producto', 'precio_unitario': Decimal(1), 'subtotal': Decimal('1.25')}))
        identifiers = [ORDER]
        for index in range(49):
            identifier = str(uuid4())
            identifiers.append(identifier)
            changes.append(Mutation('operaciones.pedidos', {'id': identifier}, None,
                {**template, 'id': identifier, 'numero': f'ORD-{index}'}))
        self.store.transact(changes, 'fifty-orders')
        def repository():
            return DynamoOrdersRepository(AdminContext(self.fresh(), ACTOR, str(uuid4()), lambda *args: True),
                lambda tenant, ids: {identifier: None for identifier in ids}, lambda *args: False)
        orders = [{'id': identifier, 'version': 1} for identifier in identifiers]
        payload = {'status': 'CONFIRMED', 'reason': 'MANUAL_OPERATION', 'detail': None}
        orders[-1]['version'] = 2
        with self.assertRaises(StorageConflict):
            repository().bulk_transition(COMPANY, orders, payload)
        self.assertTrue(all(r['estado'] == 'PENDING' for r in self.fresh().query('operaciones.pedidos')))
        orders[-1]['version'] = 1
        result = repository().bulk_transition(COMPANY, orders, payload)
        self.assertEqual(len(result), 50)
        self.assertTrue(all(row['status'] == 'CONFIRMED' for row in result))
        self.assertEqual(len(self.fresh().query('plataforma.idempotency_keys')), 50)

    def test_hundred_line_checkout_keeps_exact_stock_order_and_replay(self):
        customer, shop, node, method = [str(uuid4()) for _ in range(4)]
        scope = {'tenant_id': TENANT, 'empresa_id': COMPANY}
        changes = [Mutation('ventas_digitales.tiendas', {'id': shop}, None,
            {**scope, 'id': shop, 'dominio': 'salascorreia.pt', 'estado': 'ACTIVE', 'configuracion': {'currency': 'EUR'}}),
            Mutation('catalogo.terceros', {'id': customer}, None, {'id': customer, 'nombre': 'Cliente'}),
            Mutation('ventas_digitales.cliente_identidades', {**scope, 'cliente_id': customer}, None,
                     {**scope, 'cliente_id': customer, 'user_id': ACTOR}),
            Mutation('catalogo.monedas', {'codigo': 'EUR'}, None, {'codigo': 'EUR', 'decimales': 2}),
            Mutation('operaciones.nodos', {'id': node}, None, {'id': node, 'estado': 'ACTIVE'})]
        products = [str(uuid4()) for _ in range(100)]
        for product in products:
            key = {**scope, 'nodo_id': node, 'producto_id': product}
            changes.extend([Mutation('catalogo.productos', {'id': product}, None,
                {'id': product, 'estado': 'ACTIVE', 'nombre': 'Producto', 'precio': Decimal('1.005'), 'atributos': {}}),
                Mutation('catalogo.inventarios', key, None, {**key, 'existencia': Decimal('2'), 'reservado': Decimal(0),
                    'disponible': Decimal('2'), 'ventas_habilitadas': True, 'version': 1})])
        self.store.transact(changes, 'hundred-line-fixture')
        storage = self.fresh()
        portal = CustomerPortalService(storage, lambda claims: ACTOR, str(uuid4()))
        def delivery(store, requested_node, requested_method, destination, subtotal):
            row = storage.get('operaciones.nodos', {'id': node})
            return {'snapshot': {'kind': 'PICKUP', 'nodeId': node}, 'method_snapshot': {'id': method, 'type': 'PICKUP'},
                    'fee': Decimal(0), 'guards': [Mutation('operaciones.nodos', {'id': node}, row, row)]}
        service = CheckoutService(storage, portal, delivery)
        payload = {'domain': 'salascorreia.pt', 'node_id': node, 'delivery_method_id': method, 'delivery': {},
                   'payment_method': 'cash', 'items': [{'product_id': p, 'quantity': '1'} for p in products]}
        result = service.checkout({}, payload, 'hundred-line-order')
        self.assertEqual(result['total'], Decimal('100.50'))
        self.assertEqual(service.checkout({}, payload, 'hundred-line-order'), result)
        self.assertEqual(len([r for r in self.fresh().query('operaciones.pedido_lineas') if r['pedido_id'] == result['id']]), 100)
        stock = [r for r in self.fresh().query('catalogo.inventarios') if r['nodo_id'] == node]
        self.assertEqual(len(stock), 100)
        self.assertTrue(all(r['reservado'] == 1 and r['existencia'] == 2 for r in stock))
