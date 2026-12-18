"""Orders HTTP repository over the Standard operational services.

Unsupported commands fail explicitly; this class never delegates to SQL.
"""
from tenant_security.http import HttpError
from .dynamo_read import DynamoOrderReadRepository
from .dynamo_confirmation import OrderConfirmationService
from .dynamo_fulfillment import OrderFulfillmentService
from .dynamo_return_settlement import ReturnSettlementService
from .dynamo_failed_delivery import FailedDeliveryReceiptService


class DynamoOrdersRepository(DynamoOrderReadRepository):
    def __init__(self, context, identity_names, finance_subscription):
        super().__init__(context, identity_names, finance_subscription)
        self.confirmation = OrderConfirmationService(context, finance_subscription)
        self.fulfillment = OrderFulfillmentService(context, finance_subscription)
        self.return_service = ReturnSettlementService(context)
        self.failed_delivery = FailedDeliveryReceiptService(context, finance_subscription)

    @staticmethod
    def pending(*args, **kwargs):
        raise HttpError(503, 'This command is not certified for the selected storage', code='serverless_contract_pending')

    create = pending

    def bulk_transition(self, company, orders, payload):
        from standard_serverless.buffer import AtomicBuffer
        from standard_serverless.admin import AdminContext
        from uuid import UUID
        if not isinstance(orders, list) or not 1 <= len(orders) <= 50:
            raise HttpError(400, 'Invalid bulk command', code='invalid_request')
        identifiers = [str(UUID(str(row['id']))) for row in orders]
        if len(set(identifiers)) != len(identifiers):
            raise HttpError(400, 'Duplicate order in bulk command', code='invalid_request')
        storage = AtomicBuffer(self.storage)
        context = AdminContext(storage, self.context.actor_id, self.context.correlation_id, self.context.permission_check)
        repository = DynamoOrdersRepository(context, self.identity_names, self.finance_subscription)
        results = [repository.transition(company, row['id'], {**payload, 'version': row['version'],
                    '_idempotency_key': None}) for row in orders]
        storage.commit()
        return results

    def correct_address(self, company, identifier, payload):
        from .dynamo_address import correct_address
        return correct_address(self, company, identifier, payload)

    def transition(self, company, identifier, payload):
        if 'return_items' in payload:
            self.get(company, identifier)
            self.failed_delivery.receive(company, identifier, payload, payload.get('_idempotency_key'))
            return self.get(company, identifier)
        self.get(company, identifier)
        key = payload.get('_idempotency_key') or f'standard:{identifier}:{payload["version"]}'
        if payload.get('status') == 'CONFIRMED':
            self.confirmation.confirm(company, identifier, payload, key)
        elif payload.get('status') == 'CANCELLED':
            self.fulfillment.cancel(company, identifier, payload, key)
        else:
            raise HttpError(409, 'Use the command that owns this transition', code='invalid_transition')
        return self.get(company, identifier)

    def complete_pickup(self, company, identifier, version, evidence):
        self.get(company, identifier)
        key = f'pickup:{identifier}:{version}'
        self.fulfillment.pickup(company, identifier, version, evidence, key)
        return self.get(company, identifier)

    def returns(self, company, identifier):
        return self.return_service.read(company, identifier)

    def request_return(self, company, identifier, payload, key):
        self.return_service.read(company, identifier)
        result = self.return_service.request(company, identifier, payload['items'], payload['reason'], key)
        return self.return_service.read(company, identifier, result['case']['id'])

    def decide_return(self, company, identifier, payload):
        case = self.return_service.required('operaciones.devoluciones_pedido', identifier)
        self.return_service.read(company, case['pedido_id'], identifier)
        result = self.return_service.decide(company, identifier, payload['version'], payload['decision'], payload['detail'])
        return self.return_service.read(company, result['case']['pedido_id'], identifier)

    def receive_return(self, company, identifier, payload):
        case = self.return_service.required('operaciones.devoluciones_pedido', identifier)
        self.return_service.read(company, case['pedido_id'], identifier)
        result = self.return_service.receive(company, identifier, payload['version'], payload['node_id'], payload['items'], payload['detail'])
        return self.return_service.read(company, result['case']['pedido_id'], identifier)

    def settle_return(self, company, identifier, payload):
        case = self.return_service.required('operaciones.devoluciones_pedido', identifier)
        self.return_service.read(company, case['pedido_id'], identifier)
        result = self.return_service.settle(company, identifier, payload['version'], payload['refund_reference'],
                                             payload['credit_note_reference'], payload['detail'])
        return self.return_service.read(company, result['case']['pedido_id'], identifier)
