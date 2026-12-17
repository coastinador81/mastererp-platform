"""Atomic Standard order confirmation, including manual review without Finance.

Domain service, not an HTTP repository/projection. Finance subscription must be
resolved by the canonical control plane on each request. Provider payments and
Finance posting keep their owning commands; this service cannot mark them paid.
"""
from copy import deepcopy
from datetime import datetime, timezone
from uuid import UUID, uuid4

from standard_serverless import Mutation, StorageConflict
from standard_serverless.commands import Command
from tenant_security.http import HttpError


MANUAL = frozenset(('mobile', 'transfer', 'mobile_payment', 'bank_transfer', 'custom'))


class OrderConfirmationService:
    def __init__(self, context, finance_subscription):
        if not callable(finance_subscription):
            raise ValueError('Canonical Finance subscription resolver required')
        self.context, self.storage = context, context.storage
        self.finance_subscription = finance_subscription

    def order(self, company, identifier):
        if str(UUID(str(company))) != self.storage.scope.company_id:
            raise PermissionError('Company differs from binding')
        self.context.require('erp.operations', 'operations.orders.write')
        current = self.storage.get('operaciones.pedidos', {'id': str(UUID(str(identifier)))})
        if current is None:
            raise HttpError(404, 'Order not found', code='not_found')
        self.context.require('erp.operations', 'operations.orders.write', current['sucursal_id'])
        return current

    def without_finance(self):
        subscribed = self.finance_subscription(self.storage.scope.tenant_id, self.storage.scope.company_id)
        if type(subscribed) is not bool:
            raise HttpError(503, 'Finance subscription could not be verified', code='subscription_unavailable')
        if subscribed:
            raise HttpError(409, 'Use the Finance confirmation and payment review flow', code='finance_required')

    @staticmethod
    def validate(version, reason, detail, *, review):
        if type(version) is not int or version < 1:
            raise HttpError(400, 'Positive integer version required', code='invalid_request')
        if not isinstance(reason, str) or not 1 <= len(reason.strip()) <= 80:
            raise HttpError(400, 'Reason required', code='invalid_request')
        if detail is not None and (not isinstance(detail, str) or len(detail) > 500):
            raise HttpError(400, 'Invalid detail', code='invalid_request')
        detail = detail.strip() if isinstance(detail, str) else None
        if review and (not detail or not 3 <= len(detail) <= 300):
            raise HttpError(400, 'Manual review evidence required', code='invalid_request')
        return reason.strip(), detail or None

    def confirm(self, company, identifier, payload, idempotency_key):
        """Return the confirmed domain record; all writes happen in one transaction."""
        current = self.order(company, identifier)
        review = payload.get('payment_review', False)
        if type(review) is not bool:
            raise HttpError(400, 'Invalid payment review flag', code='invalid_request')
        if payload.get('status') != 'CONFIRMED' or (review and payload.get('reason') != 'PAYMENT_VALIDATED'):
            raise HttpError(400, 'Invalid confirmation command', code='invalid_request')
        reason, detail = self.validate(payload.get('version'), payload.get('reason'), payload.get('detail'), review=review)
        if review:
            self.context.require('erp.operations', 'operations.orders.read')
            self.context.require('erp.operations', 'operations.orders.read', current['sucursal_id'])
            self.context.require('digital_sales.ecommerce', 'digital_sales.ecommerce.payments.review', current['sucursal_id'])
        self.without_finance()
        operation = 'digital_sales.ecommerce.payments.review' if review else 'operations.orders.transition'
        command = Command(self.storage, self.context.actor_id, operation, idempotency_key,
                          {'company': company, 'order': current['id'], 'version': payload['version'],
                           'status': 'CONFIRMED', 'reason': reason, 'detail': detail})
        replay, result = command.replay()
        if replay:
            return result
        if current['version'] != payload['version']:
            raise StorageConflict('Stale order version')
        if current['estado'] != 'PENDING':
            raise StorageConflict('Pending order required')
        payment = deepcopy(current['pago_snapshot'])
        method, status = payment.get('method'), payment.get('status')
        if review:
            if method not in MANUAL or status != 'PENDING_VERIFICATION':
                raise StorageConflict('Pending manual payment required')
            if any(row['pedido_id'] == current['id'] for row in self.storage.query('administracion.revisiones_pago')):
                raise StorageConflict('Payment already has a review')
        elif not ((method in ('cash', 'pos') and status == 'PENDING_COLLECTION')
                  or (method in MANUAL and status == 'VALIDATED')):
            raise StorageConflict('Payment not ready for operational confirmation')
        stamp = datetime.now(timezone.utc).isoformat()
        changes = []
        if review:
            review_id = str(uuid4())
            payment.update(status='VALIDATED', review_id=review_id, reviewed_at=stamp,
                           reviewed_by=self.context.actor_id, review_owner='ecommerce')
            changes.append(Mutation('administracion.revisiones_pago', {'id': review_id}, None,
                {'id': review_id, 'tenant_id': self.storage.scope.tenant_id, 'empresa_id': company,
                 'pedido_id': current['id'], 'estado': 'VALIDATED', 'motivo': detail,
                 'evidencia': {'source': 'ecommerce'}, 'creado_por': self.context.actor_id,
                 'creado_en': stamp, 'idempotency_key': idempotency_key}))
            changes.append(self.context.audit('pedido', current['id'], operation))
        updated = {**current, 'estado': 'CONFIRMED', 'pago_snapshot': payment,
                   'version': current['version'] + 1, 'actualizado_en': stamp}
        event = str(uuid4())
        changes.extend([
            Mutation('operaciones.pedidos', {'id': current['id']}, current, updated),
            Mutation('operaciones.pedido_eventos', {'id': event}, None,
                     {'id': event, 'tenant_id': self.storage.scope.tenant_id, 'empresa_id': company,
                      'pedido_id': current['id'], 'estado_anterior': 'PENDING', 'estado_nuevo': 'CONFIRMED',
                      'motivo': reason, 'detalle': detail, 'actor_id': self.context.actor_id,
                      'correlation_id': self.context.correlation_id, 'creado_en': stamp}),
            self.context.audit('pedido', current['id'], 'operations.orders.transition'),
            command.mutation(current['id'], updated)])
        self.context.transact(changes)
        return deepcopy(updated)
