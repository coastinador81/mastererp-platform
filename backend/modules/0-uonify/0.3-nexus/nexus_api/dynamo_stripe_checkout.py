"""Standard Stripe authority: scoped customer commands and persistent attempts.

Trusted runtime binding chooses storage/environment. Verified actor resolver must
authorize the requested tenant/company in the canonical Uonify control plane.
No HTTP routing or Stripe credentials live in this adapter.
"""
from copy import deepcopy
from datetime import datetime, timezone
import re
import hashlib
import json
from uuid import UUID, uuid4

from standard_serverless import Mutation, StorageConflict
from standard_serverless.payment_units import minor_units
from standard_serverless.timestamps import parse_instant
from tenant_security.http import HttpError
from .stripe_adapter import StripeAdapter


class DynamoStripeCheckoutAuthority:
    def __init__(self, storage, verified_actor, environment, correlation_id):
        if environment not in ('test', 'live') or not callable(verified_actor):
            raise ValueError('Trusted Stripe environment and identity resolver required')
        self.storage, self.resolve_actor, self.environment = storage, verified_actor, environment
        self.correlation_id = str(UUID(str(correlation_id)))

    def customer(self, claims):
        actor = str(UUID(str(self.resolve_actor(claims, self.storage.scope.tenant_id, self.storage.scope.company_id))))
        links = [row for row in self.storage.query('ventas_digitales.cliente_identidades') if row['user_id'] == actor]
        if len(links) != 1:
            raise PermissionError('Linked customer required')
        return actor, links[0]['cliente_id'], links[0]

    def scope(self, **fields):
        return {'tenant_id': self.storage.scope.tenant_id, 'empresa_id': self.storage.scope.company_id, **fields}

    def mode(self, record):
        # Imported snapshot records are test-only until explicitly reconnected.
        if record.get('environment', 'test') != self.environment:
            raise StorageConflict('Payment record belongs to another Stripe environment')

    def required(self, table, identifier):
        row = self.storage.get(table, {'id': str(UUID(str(identifier)))})
        if row is None:
            raise HttpError(404, 'Payment resource not found', code='not_found')
        return row

    def audit(self, actor, identifier, status, stamp):
        event = str(uuid4())
        return Mutation('auditoria.events', {'id': event}, None,
            {'id': event, 'tenant_id': self.storage.scope.tenant_id, 'actor_user_id': actor,
             'module_code': '0.3-nexus', 'entity_type': 'payment_attempt', 'entity_id': identifier,
             'action': 'integrations.payment.checkout.webhook', 'correlation_id': self.correlation_id,
             'metadata': {'provider_code': 'STRIPE', 'status': status, 'environment': self.environment}, 'created_at': stamp})

    def commit(self, changes):
        self.storage.transact(changes, uuid4().hex)

    def methods(self, store, connection):
        config = store['configuracion'].get('paymentProviders', {}).get('stripe', {})
        if config.get('enabled') is not True:
            raise StorageConflict('Stripe is not enabled for store')
        detected = {row['code'] for row in connection.get('payment_methods', []) if isinstance(row, dict)}
        selected = config.get('methods')
        if selected is None:
            methods = sorted(detected & {'card', 'link'})
        elif isinstance(selected, dict) and all(type(value) is bool for value in selected.values()):
            methods = sorted(code for code, enabled in selected.items() if enabled and code in detected)
        else:
            raise StorageConflict('Invalid Stripe store methods')
        methods = [method for method in methods if method in StripeAdapter.CHECKOUT_METHODS]
        if not methods:
            raise StorageConflict('No available Stripe payment method')
        return methods

    def checkout_start(self, claims, domain, order_id, key):
        actor, customer, identity = self.customer(claims)
        if not isinstance(key, str) or not 8 <= len(key.strip()) <= 128 or not isinstance(domain, str):
            raise HttpError(400, 'Invalid payment request', code='invalid_request')
        key = key.strip()
        stores = [row for row in self.storage.query('ventas_digitales.tiendas')
                  if row['dominio'].lower() == domain.strip().lower() and row['estado'] == 'ACTIVE']
        if len(stores) != 1:
            raise HttpError(404, 'Store not found', code='not_found')
        store = stores[0]
        order = self.required('operaciones.pedidos', order_id)
        if order['cliente_id'] != customer:
            raise HttpError(404, 'Order not found', code='not_found')
        payment = order['pago_snapshot']
        self.mode(payment)
        if order['estado'] != 'PENDING' or payment.get('method') != 'stripe' or payment.get('status') != 'PENDING_PAYMENT':
            raise StorageConflict('Order is not payable')
        connections = [row for row in self.storage.query('integraciones.proveedor_onboardings')
                       if row['provider_code'] == 'STRIPE' and row.get('environment', 'test') == self.environment]
        connections.sort(key=lambda row: parse_instant(row['created_at']), reverse=True)
        latest_key = {'provider_code': 'STRIPE', 'environment': self.environment}
        latest_index = self.storage.get('runtime.provider_latest', latest_key)
        if latest_index is not None:
            connections = [row for row in connections if row['id'] == latest_index['onboarding_id']]
        if not connections:
            raise StorageConflict('Stripe connection unavailable')
        connection = connections[0]
        self.mode(connection)
        if connection['status'] != 'CONNECTED' or connection['charges_enabled'] is not True or not connection.get('provider_account_ref'):
            raise StorageConflict('Stripe connection unavailable')
        methods = self.methods(store, connection)
        units = minor_units('STRIPE', order['moneda'], order['total'])
        company = self.required('organizacion.companies', self.storage.scope.company_id)
        if not re.fullmatch('[A-Z]{2}', company.get('country_code', '')):
            raise StorageConflict('Company legal country unavailable')
        existing = [row for row in self.storage.query('integraciones.proveedor_pago_intentos')
                    if row['pedido_id'] == order['id'] or row['cliente_id'] == customer and row['idempotency_key'] == key]
        stamp = datetime.now(timezone.utc).isoformat()
        if existing:
            if len(existing) != 1:
                raise StorageConflict('Conflicting payment attempts')
            attempt = existing[0]
            self.mode(attempt)
            if (attempt['pedido_id'] != order['id'] or attempt['cliente_id'] != customer or attempt['idempotency_key'] != key
                    or attempt['provider_account_ref'] != connection['provider_account_ref']
                    or attempt['amount_minor'] != units or attempt['currency'] != order['moneda']):
                raise StorageConflict('Payment idempotency conflict')
        else:
            identifier = str(uuid4())
            attempt = {**self.scope(), 'id': identifier, 'tienda_id': store['id'], 'pedido_id': order['id'],
                'cliente_id': customer, 'onboarding_id': connection['id'], 'provider_code': 'STRIPE',
                'provider_account_ref': connection['provider_account_ref'], 'provider_session_ref': None,
                'idempotency_key': key, 'amount_minor': units, 'currency': order['moneda'], 'status': 'CREATED',
                'version': 1, 'created_at': stamp, 'updated_at': stamp, 'completed_at': None, 'environment': self.environment}
            order_key = {'order_id': order['id'], 'provider_code': 'STRIPE'}
            customer_key = {'customer_id': customer, 'provider_code': 'STRIPE', 'idempotency_key': key}
            identity_key = {name: identity[name] for name in ('tenant_id', 'empresa_id', 'cliente_id')}
            if latest_index is not None and latest_index['onboarding_id'] != connection['id']:
                raise StorageConflict('Stripe connection changed')
            self.commit([Mutation('integraciones.proveedor_pago_intentos', {'id': identifier}, None, attempt),
                Mutation('runtime.provider_latest', latest_key, latest_index, latest_index),
                Mutation('runtime.provider_order_attempts', order_key, None, {**self.scope(), **order_key, 'attempt_id': identifier}),
                Mutation('runtime.provider_checkout_keys', customer_key, None, {**self.scope(), **customer_key, 'attempt_id': identifier}),
                Mutation('operaciones.pedidos', {'id': order['id']}, order, order),
                Mutation('ventas_digitales.tiendas', {'id': store['id']}, store, store),
                Mutation('organizacion.companies', {'id': company['id']}, company, company),
                Mutation('integraciones.proveedor_onboardings', {'id': connection['id']}, connection, connection),
                Mutation('ventas_digitales.cliente_identidades', identity_key, identity, identity)])
        return {'attempt_id': attempt['id'], 'order_id': order['id'], 'order_number': order['numero'],
                'amount_minor': int(attempt['amount_minor']), 'currency': attempt['currency'].lower(),
                'country_code': company['country_code'], 'provider_account_ref': attempt['provider_account_ref'],
                'domain': store['dominio'], 'status': attempt['status'], 'payment_methods': methods}

    def checkout_attach(self, claims, attempt_id, session_id):
        _, customer, _ = self.customer(claims)
        attempt = self.required('integraciones.proveedor_pago_intentos', attempt_id)
        self.mode(attempt)
        if attempt['cliente_id'] != customer:
            raise HttpError(404, 'Payment attempt not found', code='not_found')
        if not isinstance(session_id, str) or not re.fullmatch(r'cs_[A-Za-z0-9_]{3,195}', session_id):
            raise HttpError(400, 'Invalid Checkout session', code='invalid_request')
        expected_prefix = 'cs_live_' if self.environment == 'live' else 'cs_test_'
        if not session_id.startswith(expected_prefix):
            raise StorageConflict('Checkout session environment differs')
        if attempt.get('provider_session_ref') not in (None, session_id):
            raise StorageConflict('Payment session conflict')
        if attempt.get('provider_session_ref') == session_id:
            return {'attempt_id': attempt['id'], 'session_id': session_id, 'status': attempt['status']}
        primary = {'provider_code': 'STRIPE', 'session_id': session_id}
        updated = {**attempt, 'provider_session_ref': session_id, 'version': attempt['version'] + 1,
                   'status': 'SESSION_READY' if attempt['status'] == 'CREATED' else attempt['status'],
                   'updated_at': datetime.now(timezone.utc).isoformat()}
        self.commit([Mutation('integraciones.proveedor_pago_intentos', {'id': attempt['id']}, attempt, updated),
                     Mutation('runtime.provider_sessions', primary, None, {**self.scope(), **primary, 'attempt_id': attempt['id']})])
        return {'attempt_id': attempt['id'], 'session_id': session_id, 'status': updated['status']}

    def checkout_status(self, claims, order_id):
        _, customer, _ = self.customer(claims)
        order = self.required('operaciones.pedidos', order_id)
        if order['cliente_id'] != customer:
            raise HttpError(404, 'Order not found', code='not_found')
        attempts = [row for row in self.storage.query('integraciones.proveedor_pago_intentos')
                    if row['pedido_id'] == order['id'] and row['cliente_id'] == customer]
        if len(attempts) != 1:
            raise HttpError(404, 'Payment attempt not found', code='not_found')
        attempt = attempts[0]
        self.mode(attempt)
        return {'order_id': order['id'], 'order_number': order['numero'], 'order_status': order['estado'],
                'payment_status': attempt['status'], 'amount_minor': int(attempt['amount_minor']), 'currency': attempt['currency'].lower()}

    def checkout_webhook(self, values):
        """Called only after connector signature verification and server binding lookup."""
        event_type, event_id = values.get('event_type'), values.get('event_id')
        if (type(values.get('livemode')) is not bool or values['livemode'] != (self.environment == 'live')
                or not isinstance(event_id, str) or not 8 <= len(event_id) <= 200
                or event_type not in ('checkout.session.completed', 'checkout.session.async_payment_succeeded', 'checkout.session.async_payment_failed')
                or type(values.get('amount_total')) is not int or values['amount_total'] <= 0
                or not isinstance(values.get('account_ref'), str) or not re.fullmatch(r'acct_[A-Za-z0-9_]{3,195}', values['account_ref'])
                or not isinstance(values.get('session_id'), str) or not re.fullmatch(r'cs_[A-Za-z0-9_]{3,195}', values['session_id'])
                or values.get('payment_status') not in ('paid', 'unpaid')
                or not isinstance(values.get('currency'), str) or not re.fullmatch('[a-z]{3}', values['currency'])):
            raise HttpError(400, 'Invalid Stripe payment event', code='invalid_request')
        if not values['session_id'].startswith('cs_live_' if self.environment == 'live' else 'cs_test_'):
            raise StorageConflict('Checkout session environment differs')
        if ((event_type == 'checkout.session.async_payment_succeeded' and values['payment_status'] != 'paid')
                or (event_type == 'checkout.session.async_payment_failed' and values['payment_status'] != 'unpaid')):
            raise HttpError(400, 'Invalid asynchronous payment result', code='invalid_request')
        try:
            created = parse_instant(values['created_at'])
        except (ValueError, KeyError):
            raise HttpError(400, 'Invalid Stripe event timestamp', code='invalid_request') from None
        attempts = [row for row in self.storage.query('integraciones.proveedor_pago_intentos')
                    if row['provider_code'] == 'STRIPE' and row['provider_account_ref'] == values.get('account_ref')
                    and row.get('provider_session_ref') == values.get('session_id')]
        if len(attempts) != 1:
            raise HttpError(404, 'Payment attempt not found', code='not_found')
        attempt = attempts[0]
        self.mode(attempt)
        if attempt['amount_minor'] != values['amount_total'] or attempt['currency'].lower() != values['currency']:
            raise StorageConflict('Payment amount or currency mismatch')
        fingerprint = hashlib.sha256(json.dumps({key: values[key] for key in (
            'account_ref', 'session_id', 'event_type', 'payment_status', 'amount_total', 'currency', 'livemode')},
            sort_keys=True, separators=(',', ':')).encode() + created.isoformat().encode()).hexdigest()
        key = {'provider_code': 'STRIPE', 'provider_event_id': event_id}
        prior = self.storage.get('integraciones.proveedor_pago_eventos', key)
        if prior is not None:
            if (prior['intento_id'] != attempt['id'] or prior['event_type'] != event_type
                    or parse_instant(prior['provider_created_at']) != created
                    or prior.get('fingerprint', fingerprint) != fingerprint):
                raise StorageConflict('Provider event identity conflict')
            return {'received': True, 'duplicate': True}
        previous = [row for row in self.storage.query('integraciones.proveedor_pago_eventos') if row['intento_id'] == attempt['id']]
        latest = max((parse_instant(row['provider_created_at']) for row in previous), default=None)
        target = 'FAILED' if event_type == 'checkout.session.async_payment_failed' else 'PAID' if values['payment_status'] == 'paid' else 'PROCESSING'
        stamp = datetime.now(timezone.utc).isoformat()
        ledger = Mutation('integraciones.proveedor_pago_eventos', key, None,
            {**key, 'intento_id': attempt['id'], 'event_type': event_type, 'provider_created_at': created.isoformat(),
             'received_at': stamp, 'fingerprint': fingerprint, 'environment': self.environment})
        # A late failure must never undo a payment. A paid success remains
        # authoritative even if an older creation timestamp arrives after failure.
        ignored = attempt['status'] == 'PAID' or (target != 'PAID' and latest is not None and created < latest)
        ignored = ignored or attempt['status'] == 'FAILED' and target == 'PROCESSING'
        if ignored:
            self.commit([ledger, Mutation('integraciones.proveedor_pago_intentos', {'id': attempt['id']}, attempt, attempt)])
            return {'received': True, 'duplicate': attempt['status'] == 'PAID', 'ignored': True}
        order = self.required('operaciones.pedidos', attempt['pedido_id'])
        self.mode(order['pago_snapshot'])
        if (order['estado'] != 'PENDING' or order['pago_snapshot'].get('method') != 'stripe'
                or order['pago_snapshot'].get('status') not in ('PENDING_PAYMENT', 'PROCESSING', 'FAILED')):
            raise StorageConflict('Order is not payable')
        payment = {**deepcopy(order['pago_snapshot']), 'status': target, 'provider': 'stripe', 'session_id': values['session_id']}
        if target == 'PAID':
            payment['paid_at'] = stamp
            payment.pop('failed_at', None)
        elif target == 'FAILED':
            payment['failed_at'] = stamp
        updated_order = {**order, 'pago_snapshot': payment, 'version': order['version'] + 1, 'actualizado_en': stamp}
        updated_attempt = {**attempt, 'status': target, 'version': attempt['version'] + 1, 'updated_at': stamp,
                           'completed_at': stamp if target in ('PAID', 'FAILED') else attempt.get('completed_at')}
        changes = [ledger, Mutation('operaciones.pedidos', {'id': order['id']}, order, updated_order),
                   Mutation('integraciones.proveedor_pago_intentos', {'id': attempt['id']}, attempt, updated_attempt),
                   self.audit(order['creado_por'], attempt['id'], target, stamp)]
        if target == 'PAID':
            updated_order['estado'] = 'CONFIRMED'
            identifier = str(uuid4())
            changes.append(Mutation('operaciones.pedido_eventos', {'id': identifier}, None,
                {**self.scope(), 'id': identifier, 'pedido_id': order['id'], 'estado_anterior': 'PENDING',
                 'estado_nuevo': 'CONFIRMED', 'motivo': 'STRIPE_PAYMENT', 'detalle': None,
                 'actor_id': order['creado_por'], 'correlation_id': self.correlation_id, 'creado_en': stamp}))
        self.commit(changes)
        return {'received': True, 'duplicate': False, 'order_id': order['id'], 'status': target}
