"""Real DynamoDB Local transactions; opt in with STANDARD_DYNAMO_LOCAL_ENDPOINT.

Only loopback HTTP endpoints are accepted. Each test creates its own local table;
no AWS credentials, source database or staging-table state are used.
"""
from concurrent.futures import ThreadPoolExecutor
import os
import json
from pathlib import Path
from threading import Barrier
from unittest import TestCase, skipUnless
from urllib.parse import urlparse
from uuid import uuid4

import boto3
from botocore.config import Config
from standard_serverless import BoundStore, Mutation, Scope, StorageConflict, StorageNotActive
from standard_serverless.admin import AdminContext
from standard_serverless.store import wire, DESERIALIZER
from preparation_api.dynamo_repository import DynamoPreparationRepository
from test_dynamo_preparation import Memory, TENANT, COMPANY, ACTOR, NODE, ORDER, LINE


ENDPOINT = os.environ.get('STANDARD_DYNAMO_LOCAL_ENDPOINT')


@skipUnless(ENDPOINT, 'Requires isolated DynamoDB Local')
class DynamoLocalPreparationTests(TestCase):
    def setUp(self):
        endpoint = urlparse(ENDPOINT)
        if endpoint.scheme != 'http' or endpoint.hostname not in ('127.0.0.1', 'localhost') or not endpoint.port:
            raise ValueError('Only explicit loopback DynamoDB Local is allowed')
        self.client = boto3.client('dynamodb', endpoint_url=ENDPOINT, region_name='us-west-1',
                                   aws_access_key_id='local', aws_secret_access_key='local',
                                   config=Config(retries={'max_attempts': 0}, connect_timeout=2, read_timeout=10))
        self.addCleanup(self.client.close)
        self.table = 'preparation-local-' + uuid4().hex
        self.client.create_table(TableName=self.table, BillingMode='PAY_PER_REQUEST',
            KeySchema=[{'AttributeName': 'PK', 'KeyType': 'HASH'}, {'AttributeName': 'SK', 'KeyType': 'RANGE'}],
            AttributeDefinitions=[{'AttributeName': 'PK', 'AttributeType': 'S'}, {'AttributeName': 'SK', 'AttributeType': 'S'}])
        self.addCleanup(lambda: self.client.delete_table(TableName=self.table))
        self.store = BoundStore(self.client, self.table, Scope(TENANT, COMPANY, 1))
        self.marker = {'PK': {'S': self.store.scope.partition}, 'SK': {'S': 'RUNTIME#STATE'}}
        self.client.put_item(TableName=self.table, Item={**self.marker, 'status': {'S': 'ACTIVE'}, 'binding_version': {'N': '1'}})
        for table, rows in Memory().rows.items():
            for row in rows:
                if table == 'catalogo.inventarios':
                    key = {name: row[name] for name in ('tenant_id', 'empresa_id', 'nodo_id', 'producto_id')}
                elif table == 'catalogo.reserva_inventario_lineas':
                    key = {name: row[name] for name in ('tenant_id', 'empresa_id', 'reserva_id', 'producto_id')}
                else:
                    key = {'id': row['id']}
                self.client.put_item(TableName=self.table, Item={**self.store.key(table, key),
                    'sourceTable': {'S': table}, 'sourceKey': wire(key), 'record': wire(row),
                    'format': {'S': 'standard-snapshot-staging-v1'}})
        self.repo = DynamoPreparationRepository(AdminContext(self.store, ACTOR, str(uuid4()), lambda *args: True))

    def preparing(self):
        self.repo.start(COMPANY, ORDER, {'node_id': NODE, 'order_version': 1})
        return self.repo.item(COMPANY, ORDER, LINE, {'version': 1, 'status': 'DONE'})

    def test_real_engine_commits_preparation_and_exact_stock_together(self):
        prep = self.preparing()
        self.repo.complete(COMPANY, ORDER, {'version': prep['version']})
        order = self.store.get('operaciones.pedidos', {'id': ORDER})
        stock = self.store.query('catalogo.inventarios')[0]
        self.assertEqual(order['estado'], 'READY')
        self.assertEqual(str(stock['existencia']), '8.75')
        self.assertEqual(stock['reservado'], 0)
        self.assertEqual(len(self.store.query('catalogo.movimientos_inventario')), 1)

    def test_inactive_runtime_rejects_all_writes(self):
        self.client.put_item(TableName=self.table, Item={**self.marker, 'status': {'S': 'FROZEN'}, 'binding_version': {'N': '1'}})
        with self.assertRaises(StorageNotActive):
            self.repo.start(COMPANY, ORDER, {'node_id': NODE, 'order_version': 1})
        self.assertFalse(self.store.query('operaciones.preparaciones'))
        self.assertEqual(self.store.get('operaciones.pedidos', {'id': ORDER})['estado'], 'CONFIRMED')

    def test_concurrent_checklist_change_rejects_completion_without_consuming_stock(self):
        prep = self.preparing()
        original = self.store.transact
        injected = False

        def conflict(changes, token):
            nonlocal injected
            if not injected:
                injected = True
                key = self.repo.key(ORDER, linea_id=LINE)
                before = self.store.get('operaciones.preparacion_lineas', key)
                original([Mutation('operaciones.preparacion_lineas', key, before,
                                   {**before, 'estado': 'PENDING', 'version': before['version'] + 1})], uuid4().hex)
            return original(changes, token)

        self.store.transact = conflict
        with self.assertRaises(StorageConflict):
            self.repo.complete(COMPANY, ORDER, {'version': prep['version']})
        self.assertEqual(self.store.get('operaciones.pedidos', {'id': ORDER})['estado'], 'PREPARING')
        self.assertEqual(self.store.query('catalogo.inventarios')[0]['existencia'], 10)
        self.assertFalse(self.store.query('catalogo.movimientos_inventario'))

    def test_two_competing_stock_writes_have_only_one_winner(self):
        before = self.store.query('catalogo.inventarios')[0]
        key = {name: before[name] for name in ('tenant_id', 'empresa_id', 'nodo_id', 'producto_id')}
        barrier = Barrier(2)

        def update(delta):
            barrier.wait(timeout=5)
            try:
                self.store.transact([Mutation('catalogo.inventarios', key, before,
                    {**before, 'existencia': before['existencia'] + delta, 'version': before['version'] + 1})], uuid4().hex)
                return True
            except StorageConflict:
                return False

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(update, [1, 2]))
        self.assertEqual(sorted(results), [False, True])
        self.assertEqual(self.store.get('catalogo.inventarios', key)['version'], 3)

    def pending_manual_order(self):
        before = self.store.get('operaciones.pedidos', {'id': ORDER})
        self.store.transact([Mutation('operaciones.pedidos', {'id': ORDER}, before,
            {**before, 'estado': 'PENDING', 'sucursal_id': NODE,
             'pago_snapshot': {'method': 'bank_transfer', 'status': 'PENDING_VERIFICATION'}})], uuid4().hex)

    def confirmation_service(self):
        from orders_api.dynamo_confirmation import OrderConfirmationService
        return OrderConfirmationService(AdminContext(self.store, ACTOR, str(uuid4()), lambda *args: True),
                                        lambda tenant, company: False)

    def test_manual_review_confirmation_and_preparation_use_same_real_data_plane(self):
        self.pending_manual_order()
        payload = {'version': 1, 'status': 'CONFIRMED', 'reason': 'PAYMENT_VALIDATED',
                   'payment_review': True, 'detail': 'Store verified incoming transfer'}
        service = self.confirmation_service()
        confirmed = service.confirm(COMPANY, ORDER, payload, 'manual-review')
        self.assertEqual(service.confirm(COMPANY, ORDER, payload, 'manual-review'), confirmed)
        self.repo.start(COMPANY, ORDER, {'node_id': NODE, 'order_version': int(confirmed['version'])})
        prep = self.repo.item(COMPANY, ORDER, LINE, {'version': 1, 'status': 'DONE'})
        self.repo.complete(COMPANY, ORDER, {'version': prep['version']})
        order = self.store.get('operaciones.pedidos', {'id': ORDER})
        self.assertEqual(order['estado'], 'READY')
        self.assertEqual(order['pago_snapshot']['status'], 'VALIDATED')
        self.assertEqual(len(self.store.query('administracion.revisiones_pago')), 1)
        self.assertEqual(len(self.store.query('operaciones.pedido_eventos')), 3)
        self.assertEqual(self.store.query('catalogo.inventarios')[0]['existencia'], 10 - 1.25)

    def test_two_reviewers_cannot_confirm_same_payment_twice(self):
        self.pending_manual_order()
        original, barrier = self.store.transact, Barrier(2)

        def simultaneous(changes, token):
            barrier.wait(timeout=5)
            original(changes, token)

        self.store.transact = simultaneous

        def review(key):
            try:
                self.confirmation_service().confirm(COMPANY, ORDER,
                    {'version': 1, 'status': 'CONFIRMED', 'reason': 'PAYMENT_VALIDATED',
                     'payment_review': True, 'detail': 'Verified incoming funds'}, key)
                return True
            except StorageConflict:
                return False

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(review, ['reviewer-1', 'reviewer-2']))
        self.assertEqual(sorted(results), [False, True])
        self.assertEqual(len(self.store.query('administracion.revisiones_pago')), 1)
        self.assertEqual(len(self.store.query('operaciones.pedido_eventos')), 1)
        self.assertEqual(len(self.store.query('plataforma.idempotency_keys')), 1)

    @skipUnless(os.environ.get('STANDARD_DYNAMO_LOCAL_SNAPSHOT'), 'Requires explicit staging snapshot path')
    def test_imported_snapshot_primary_keys_and_existing_preparations_are_compatible(self):
        path = Path(os.environ['STANDARD_DYNAMO_LOCAL_SNAPSHOT'])
        with path.open(encoding='utf-8') as source:
            items = [json.loads(line)['Item'] for line in source]
        self.assertTrue(items)
        partition = items[0]['PK']['S']
        parts = partition.split('#')
        self.assertEqual((parts[0], parts[2], len(parts)), ('TENANT', 'COMPANY', 4))
        store = BoundStore(self.client, self.table, Scope(parts[1], parts[3], 1))
        for offset in range(0, len(items), 25):
            chunk = items[offset:offset + 25]
            self.assertTrue(all(item['PK']['S'] == partition for item in chunk))
            result = self.client.batch_write_item(RequestItems={self.table: [{'PutRequest': {'Item': item}} for item in chunk]})
            self.assertFalse(result.get('UnprocessedItems'))
        # Compare without printing row contents or account/customer identifiers.
        for item in items:
            primary = DESERIALIZER.deserialize(item['sourceKey'])
            self.assertEqual(store.get(item['sourceTable']['S'], primary), DESERIALIZER.deserialize(item['record']))
        repo = DynamoPreparationRepository(AdminContext(store, ACTOR, str(uuid4()), lambda *args: True))
        for prep in store.query('operaciones.preparaciones'):
            result = repo.get(store.scope.company_id, prep['pedido_id'])
            self.assertEqual(result['status'], prep['estado'])
            self.assertEqual(result['node_id'], prep['nodo_id'])
            self.assertIs(type(result['version']), int)
        from orders_api.dynamo_read import DynamoOrderReadRepository
        from standard_serverless.http import standard_response
        # Explicit test resolver: labels are not copied from the control plane.
        reader = DynamoOrderReadRepository(AdminContext(store, ACTOR, str(uuid4()), lambda *args: True),
            lambda tenant, ids: {identifier: None for identifier in ids}, lambda tenant, company: False)
        orders = store.query('operaciones.pedidos')
        for order in orders:
            detail = reader.get(store.scope.company_id, order['id'])
            decoded = json.loads(standard_response(200, detail)['body'])
            self.assertEqual(decoded['status'], order['estado'])
            self.assertIsInstance(decoded['version'], int)
            self.assertNotIsInstance(decoded['total'], str)
        filters, identifiers = {}, []
        while True:
            page = reader.list(store.scope.company_id, filters, 5)
            identifiers.extend(order['id'] for order in page['items'])
            if page['next_cursor'] is None:
                break
            filters.update(page['next_cursor'])
            if len(identifiers) > len(orders):
                self.fail('Cursor repeated orders')
        self.assertEqual(len(identifiers), len(orders))
        self.assertEqual(set(identifiers), {row['id'] for row in orders})

    def test_note_creation_replays_once_and_preserves_exact_http_types(self):
        from orders_api.dynamo_read import DynamoOrderReadRepository
        reader = DynamoOrderReadRepository(AdminContext(self.store, ACTOR, str(uuid4()), lambda *args: True),
            lambda tenant, ids: {identifier: 'Test user' for identifier in ids}, lambda tenant, company: False)
        first = reader.add_note(COMPANY, ORDER, 'Prepare carefully', 'note-key')
        self.assertEqual(first, reader.add_note(COMPANY, ORDER, 'Prepare carefully', 'note-key'))
        self.assertEqual(reader.notes(COMPANY, ORDER), [first])
        self.assertEqual(len(self.store.query('operaciones.pedido_notas')), 1)

    def fulfillment(self):
        from orders_api.dynamo_fulfillment import OrderFulfillmentService
        return OrderFulfillmentService(AdminContext(self.store, ACTOR, str(uuid4()), lambda *args: True),
                                       lambda tenant, company: False)

    def ready(self):
        prep = self.preparing()
        self.repo.complete(COMPANY, ORDER, {'version': prep['version']})
        return self.store.get('operaciones.pedidos', {'id': ORDER})

    def test_cancel_ready_reverses_consumption_in_the_same_transaction(self):
        order = self.ready()
        service = self.fulfillment()
        payload = {'version': int(order['version']), 'reason': 'CUSTOMER_REQUEST', 'detail': 'Customer cancelled'}
        result = service.cancel(COMPANY, ORDER, payload, 'cancel-ready')
        self.assertEqual(result['inventory']['status'], 'REVERSED')
        self.assertEqual(service.cancel(COMPANY, ORDER, payload, 'cancel-ready'), result)
        self.assertEqual(self.store.query('catalogo.inventarios')[0]['existencia'], 10)
        self.assertEqual(self.repo.get(COMPANY, ORDER)['status'], 'CANCELLED')

    def test_pickup_then_damaged_and_sellable_returns_preserve_exact_stock(self):
        from orders_api.dynamo_returns import OrderReturnService
        order = self.ready()
        self.fulfillment().pickup(COMPANY, ORDER, int(order['version']), {'received_by': 'Customer'}, 'pickup')
        service = OrderReturnService(AdminContext(self.store, ACTOR, str(uuid4()), lambda *args: True))
        for key, amount, sellable, condition in [('damaged', '0.25', 0, 'DAMAGED'), ('sellable', '1', 1, 'SELLABLE')]:
            requested = service.request(COMPANY, ORDER, [{'order_item_id': LINE, 'quantity': amount}], 'Return goods', key)
            authorized = service.decide(COMPANY, requested['case']['id'], 1, 'AUTHORIZED', 'Store accepted goods')
            service.receive(COMPANY, authorized['case']['id'], 2, NODE,
                [{'return_item_id': authorized['items'][0]['id'], 'received_quantity': amount,
                  'restocked_quantity': sellable, 'condition': condition}], 'Goods received at store')
        self.assertEqual(str(self.store.query('catalogo.inventarios')[0]['existencia']), '9.75')
        self.assertEqual(self.store.get('operaciones.pedidos', {'id': ORDER})['estado'], 'DELIVERED')

    def test_competing_return_authorizations_cannot_exceed_delivered_quantity(self):
        from orders_api.dynamo_returns import OrderReturnService
        order = self.ready()
        self.fulfillment().pickup(COMPANY, ORDER, int(order['version']), {'received_by': 'Customer'}, 'pickup')
        service = OrderReturnService(AdminContext(self.store, ACTOR, str(uuid4()), lambda *args: True))
        cases = [service.request(COMPANY, ORDER, [{'order_item_id': LINE, 'quantity': '1.25'}], 'Return full item', key)
                 for key in ['case-a', 'case-b']]
        original, barrier = self.store.transact, Barrier(2)

        def simultaneous(changes, token):
            barrier.wait(timeout=5)
            original(changes, token)

        self.store.transact = simultaneous

        def authorize(case):
            try:
                service.decide(COMPANY, case['case']['id'], 1, 'AUTHORIZED', 'Checked return quantity')
                return True
            except StorageConflict:
                return False

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(authorize, cases)), [False, True])
        states = sorted(row['estado'] for row in self.store.query('operaciones.devoluciones_pedido'))
        self.assertEqual(states, ['AUTHORIZED', 'REQUESTED'])

    def test_concurrent_orphan_checklist_cannot_escape_cancellation(self):
        before = self.store.get('operaciones.pedidos', {'id': ORDER})
        self.store.transact([Mutation('operaciones.pedidos', {'id': ORDER}, before,
                                     {**before, 'estado': 'PREPARING'})], uuid4().hex)
        original = self.store.transact

        def create_checklist(changes, token):
            key = self.repo.key(ORDER)
            original([Mutation('operaciones.preparaciones', key, None,
                {**key, 'nodo_id': NODE, 'estado': 'IN_PROGRESS', 'version': 1})], uuid4().hex)
            original(changes, token)

        self.store.transact = create_checklist
        with self.assertRaises(StorageConflict):
            self.fulfillment().cancel(COMPANY, ORDER, {'version': 1, 'reason': 'CUSTOMER_REQUEST'}, 'cancel-race')
        self.assertEqual(self.store.get('operaciones.pedidos', {'id': ORDER})['estado'], 'PREPARING')
        self.assertEqual(str(self.store.query('catalogo.inventarios')[0]['reservado']), '1.25')

    def test_return_settlement_guards_real_financial_records_in_dynamo(self):
        from orders_api.dynamo_return_settlement import ReturnSettlementService
        order = self.ready()
        self.fulfillment().pickup(COMPANY, ORDER, int(order['version']), {'received_by': 'Customer'}, 'pickup')
        context = AdminContext(self.store, ACTOR, str(uuid4()), lambda *args: True)
        service = ReturnSettlementService(context)
        requested = service.request(COMPANY, ORDER, [{'order_item_id': LINE, 'quantity': '1'}], 'Return one unit', 'return-one')
        authorized = service.decide(COMPANY, requested['case']['id'], 1, 'AUTHORIZED', 'Return authorized')
        received = service.receive(COMPANY, authorized['case']['id'], 2, NODE,
            [{'return_item_id': authorized['items'][0]['id'], 'received_quantity': 1,
              'restocked_quantity': 1, 'condition': 'SELLABLE'}], 'Return received')
        refund, credit, origin, movement, customer = [str(uuid4()) for _ in range(5)]
        current = self.store.get('operaciones.pedidos', {'id': ORDER})
        scope = {'tenant_id': TENANT, 'empresa_id': COMPANY}
        records = [
            ('administracion.operaciones_tesoreria', {**scope, 'id': refund, 'tipo': 'pago', 'tercero_id': customer,
                'origen_sistema': 'order_return', 'referencia_externa': received['case']['id']}),
            ('administracion.movimientos_tesoreria', {**scope, 'id': movement, 'operacion_id': refund, 'sentido': 'salida'}),
            ('administracion.documentos', {**scope, 'id': credit, 'clase': 'credito_cliente', 'cerrado': True,
                'tercero_id': customer, 'origen_sistema': 'order_return', 'referencia_externa': received['case']['id'],
                'documento_origen_id': origin}),
            ('administracion.documentos', {**scope, 'id': origin, 'clase': 'factura_cliente', 'referencia_externa': ORDER})]
        self.store.transact([Mutation(table, {'id': row['id']}, None, row) for table, row in records] +
            [Mutation('operaciones.pedidos', {'id': ORDER}, current, {**current, 'cliente_id': customer})], uuid4().hex)
        service.settle(COMPANY, received['case']['id'], 3, refund, credit, 'Checked sealed Finance records')
        result = service.read(COMPANY, ORDER, received['case']['id'])
        self.assertEqual(result['status'], 'COMPLETED')
        self.assertEqual(result['refund_reference'], refund)
        self.assertEqual([event['status'] for event in result['history']], ['REQUESTED', 'AUTHORIZED', 'RECEIVED', 'COMPLETED'])
        self.assertEqual(str(self.store.query('catalogo.inventarios')[0]['existencia']), '9.75')

    def stripe_authority(self, environment='test'):
        from nexus_api.dynamo_stripe_checkout import DynamoStripeCheckoutAuthority
        from decimal import Decimal
        customer, store, connection = [str(uuid4()) for _ in range(3)]
        scope = {'tenant_id': TENANT, 'empresa_id': COMPANY}
        before = self.store.get('operaciones.pedidos', {'id': ORDER})
        records = [
            ('ventas_digitales.cliente_identidades', {**scope, 'cliente_id': customer},
                {**scope, 'cliente_id': customer, 'user_id': ACTOR}),
            ('organizacion.companies', {'id': COMPANY}, {'id': COMPANY, 'tenant_id': TENANT, 'country_code': 'PT'}),
            ('ventas_digitales.tiendas', {'id': store}, {**scope, 'id': store, 'dominio': 'salascorreia.pt', 'estado': 'ACTIVE',
                'configuracion': {'paymentProviders': {'stripe': {'enabled': True, 'methods': {'card': True}}}}}),
            ('integraciones.proveedor_onboardings', {'id': connection}, {**scope, 'id': connection, 'provider_code': 'STRIPE',
                'provider_account_ref': 'acct_local_merchant', 'status': 'CONNECTED', 'charges_enabled': True,
                'created_at': '2026-12-16T00:00:00Z', 'environment': environment, 'payment_methods': [{'code': 'card'}]})]
        self.store.transact([Mutation(table, key, None, row) for table, key, row in records] + [
            Mutation('operaciones.pedidos', {'id': ORDER}, before, {**before, 'estado': 'PENDING',
                'cliente_id': customer, 'creado_por': ACTOR, 'numero': 'ORD-LOCAL', 'moneda': 'EUR', 'total': Decimal('1.25'),
                'pago_snapshot': {'method': 'stripe', 'status': 'PENDING_PAYMENT', 'environment': environment}})], uuid4().hex)
        return DynamoStripeCheckoutAuthority(self.store, lambda claims, tenant, company: ACTOR, environment, str(uuid4()))

    def stripe_event(self, environment='test', event_id='evt_local_payment'):
        return {'event_id': event_id, 'event_type': 'checkout.session.completed', 'created_at': '2026-12-16T12:00:00Z',
            'livemode': environment == 'live', 'account_ref': 'acct_local_merchant', 'session_id': f'cs_{environment}_fixture',
            'payment_status': 'paid', 'amount_total': 125, 'currency': 'eur'}

    def test_new_stripe_checkout_reserves_then_collects_on_one_data_plane(self):
        from decimal import Decimal
        from ecommerce_api.dynamo_checkout import CheckoutService as OrderCheckout
        from ecommerce_api.dynamo_customer import CustomerPortalService
        from nexus_api.checkout import CheckoutService as ProviderCheckout
        authority = self.stripe_authority()
        customer = self.store.query('ventas_digitales.cliente_identidades')[0]['cliente_id']
        stock = self.store.query('catalogo.inventarios')[0]
        product = stock['producto_id']
        stock_key = {name: stock[name] for name in ('tenant_id', 'empresa_id', 'nodo_id', 'producto_id')}
        self.store.transact([Mutation('catalogo.inventarios', stock_key, stock,
                                      {**stock, 'ventas_habilitadas': True})], uuid4().hex)
        method = str(uuid4())
        records = [('catalogo.productos', {'id': product}, {'id': product, 'nombre': 'Product',
                    'estado': 'ACTIVE', 'precio': Decimal('1.25'), 'atributos': {}}),
                   ('catalogo.monedas', {'codigo': 'EUR'}, {'codigo': 'EUR', 'decimales': 2}),
                   ('catalogo.terceros', {'id': customer}, {'id': customer, 'nombre': 'Customer'})]
        self.store.transact([Mutation(table, key, self.store.get(table, key), row) for table, key, row in records], uuid4().hex)
        store = self.store.query('ventas_digitales.tiendas')[0]
        self.store.transact([Mutation('ventas_digitales.tiendas', {'id': store['id']}, store,
            {**store, 'configuracion': {**store['configuracion'], 'currency': 'EUR'}})], uuid4().hex)
        def delivery(*args):
            node = self.store.get('operaciones.nodos', {'id': NODE})
            return {'snapshot': {'kind': 'PICKUP', 'nodeId': NODE}, 'method_snapshot': {'id': method, 'type': 'PICKUP'},
                    'fee': Decimal(0), 'guards': [Mutation('operaciones.nodos', {'id': NODE}, node, node)]}
        portal = CustomerPortalService(self.store, lambda claims: ACTOR, str(uuid4()))
        created = OrderCheckout(self.store, portal, delivery).checkout({}, {'domain': 'salascorreia.pt',
            'node_id': NODE, 'delivery_method_id': method, 'payment_method': 'stripe',
            'items': [{'product_id': product, 'quantity': '1', 'price': '0.01'}]}, 'new-stripe-order')
        self.assertEqual(created['total'], Decimal('1.25'))
        self.assertEqual(created['payment']['status'], 'PENDING_PAYMENT')
        class Provider:
            def create_checkout_session(self, account, payment, success, cancel, key):
                return {'session_id': 'cs_test_fixture', 'url': 'https://checkout.stripe.com/c/pay/local'}
        ProviderCheckout(authority, Provider()).start({}, 'salascorreia.pt', created['id'], 'new-stripe-session')
        authority.checkout_webhook(self.stripe_event())
        order = self.store.get('operaciones.pedidos', {'id': created['id']})
        self.assertEqual(order['estado'], 'CONFIRMED')
        self.assertEqual(order['pago_snapshot']['status'], 'PAID')
        self.repo.start(COMPANY, created['id'], {'node_id': NODE, 'order_version': int(order['version'])})
        line = next(row for row in self.store.query('operaciones.pedido_lineas') if row['pedido_id'] == created['id'])
        prep = self.repo.item(COMPANY, created['id'], line['id'], {'version': 1, 'status': 'DONE'})
        self.repo.complete(COMPANY, created['id'], {'version': prep['version']})
        order = self.store.get('operaciones.pedidos', {'id': created['id']})
        self.fulfillment().pickup(COMPANY, created['id'], int(order['version']), {'received_by': 'Customer'}, 'new-pickup')
        self.assertEqual(self.store.get('operaciones.pedidos', {'id': created['id']})['estado'], 'DELIVERED')
        self.assertEqual(self.store.query('catalogo.inventarios')[0]['existencia'], Decimal('9'))

    def test_stripe_paid_order_can_be_prepared_and_collected_on_one_data_plane(self):
        from nexus_api.checkout import CheckoutService
        authority = self.stripe_authority()
        class Provider:
            def create_checkout_session(self, account, payment, success, cancel, key):
                return {'session_id': 'cs_test_fixture', 'url': 'https://checkout.stripe.com/c/pay/local'}
        CheckoutService(authority, Provider()).start({}, 'salascorreia.pt', ORDER, 'stripe-checkout')
        authority.checkout_webhook(self.stripe_event())
        self.assertTrue(authority.checkout_webhook(self.stripe_event())['duplicate'])
        self.repo.start(COMPANY, ORDER, {'node_id': NODE, 'order_version': 2})
        prep = self.repo.item(COMPANY, ORDER, LINE, {'version': 1, 'status': 'DONE'})
        self.repo.complete(COMPANY, ORDER, {'version': prep['version']})
        order = self.store.get('operaciones.pedidos', {'id': ORDER})
        self.fulfillment().pickup(COMPANY, ORDER, int(order['version']), {'received_by': 'Customer'}, 'stripe-pickup')
        self.assertEqual(self.store.get('operaciones.pedidos', {'id': ORDER})['estado'], 'DELIVERED')
        self.assertEqual(str(self.store.query('catalogo.inventarios')[0]['existencia']), '8.75')
        self.assertEqual(len(self.store.query('integraciones.proveedor_pago_eventos')), 1)

    def test_verified_live_stripe_webhook_applies_atomically_in_local_dynamo(self):
        import hashlib
        import hmac
        from unittest.mock import patch
        from nexus_api.handler import _webhook
        authority = self.stripe_authority('live')
        started = authority.checkout_start({}, 'salascorreia.pt', ORDER, 'live-checkout')
        authority.checkout_attach({}, started['attempt_id'], 'cs_live_fixture')
        raw = json.dumps({'id': 'evt_live_local', 'type': 'checkout.session.completed', 'created': 2000,
            'livemode': True, 'account': 'acct_local_merchant', 'data': {'object': {'id': 'cs_live_fixture',
            'payment_status': 'paid', 'amount_total': 125, 'currency': 'eur'}}})
        signature = hmac.new(b'whsec_local', ('2000.' + raw).encode(), hashlib.sha256).hexdigest()
        secret = {'secret_key': 'rk_live_fixture', 'environment': 'live', 'webhook_secret': 'whsec_local'}
        with patch.dict(os.environ, {'NEXUS_STRIPE_MODE': 'live'}), patch('nexus_api.handler._secret', return_value=secret), \
                patch('nexus_api.webhook.time.time', return_value=2000):
            result = _webhook({'body': raw, 'headers': {'stripe-signature': 't=2000,v1=' + signature}}, authority)
        self.assertEqual(result['status'], 'PAID')
        self.assertEqual(self.store.get('operaciones.pedidos', {'id': ORDER})['estado'], 'CONFIRMED')

    def test_competing_paid_events_confirm_once_and_reconcile_on_retry(self):
        authority = self.stripe_authority()
        started = authority.checkout_start({}, 'salascorreia.pt', ORDER, 'race-checkout')
        authority.checkout_attach({}, started['attempt_id'], 'cs_test_fixture')
        original, barrier = self.store.transact, Barrier(2)
        def simultaneous(changes, token):
            barrier.wait(timeout=5)
            original(changes, token)
        self.store.transact = simultaneous
        events = [self.stripe_event(event_id='evt_race_' + suffix) for suffix in ('a', 'b')]
        def apply(event):
            try:
                authority.checkout_webhook(event)
                return True
            except StorageConflict:
                return False
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(apply, events)), [False, True])
        self.store.transact = original
        for event in events:
            self.assertTrue(authority.checkout_webhook(event)['duplicate'])
        self.assertEqual(len(self.store.query('operaciones.pedido_eventos')), 1)
        self.assertEqual(len(self.store.query('integraciones.proveedor_pago_eventos')), 2)
