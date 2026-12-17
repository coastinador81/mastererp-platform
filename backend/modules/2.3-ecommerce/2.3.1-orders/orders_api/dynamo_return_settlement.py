"""Finance-owned closure of an order return using actual sealed records."""
from datetime import datetime, timezone
from uuid import UUID

from standard_serverless import Mutation, StorageConflict
from .dynamo_returns import OrderReturnService


class ReturnSettlementService(OrderReturnService):
    def settle(self, company, case_id, version, refund_id, credit_id, detail):
        if str(UUID(str(company))) != self.storage.scope.company_id:
            raise PermissionError('Company differs from binding')
        self.context.require('erp.finance', 'administration.returns.settle')
        detail = self.detail(detail)
        case = self.required('operaciones.devoluciones_pedido', case_id)
        self.version(case, version)
        if case['estado'] != 'RECEIVED':
            raise StorageConflict('Received return required')
        order = self.required('operaciones.pedidos', case['pedido_id'])
        refund = self.required('administracion.operaciones_tesoreria', refund_id)
        credit = self.required('administracion.documentos', credit_id)
        movements = [row for row in self.storage.query('administracion.movimientos_tesoreria')
                     if row['operacion_id'] == refund['id'] and row['sentido'] == 'salida']
        if (refund['tipo'] != 'pago' or refund['tercero_id'] != order['cliente_id']
                or refund['origen_sistema'] != 'order_return' or refund['referencia_externa'] != case['id'] or not movements):
            raise StorageConflict('Recorded return refund required')
        if (credit['clase'] != 'credito_cliente' or credit['cerrado'] is not True
                or credit['tercero_id'] != order['cliente_id'] or credit['origen_sistema'] != 'order_return'
                or credit['referencia_externa'] != case['id']):
            raise StorageConflict('Sealed customer credit note required')
        origin = self.required('administracion.documentos', credit['documento_origen_id'])
        if origin['clase'] != 'factura_cliente' or origin['referencia_externa'] != order['id']:
            raise StorageConflict('Credit note does not originate from this order')
        stamp = datetime.now(timezone.utc).isoformat()
        updated = {**case, 'estado': 'COMPLETED', 'referencia_reembolso': refund['id'],
                   'referencia_nota_credito': credit['id'], 'completado_por': self.context.actor_id,
                   'completado_en': stamp, 'version': case['version'] + 1}
        # Every financial reference is read-guarded in the same transaction as closure.
        references = [('operaciones.pedidos', order), ('administracion.operaciones_tesoreria', refund),
                      ('administracion.documentos', credit), ('administracion.documentos', origin),
                      ('administracion.movimientos_tesoreria', movements[0])]
        changes = [Mutation(table, {'id': row['id']}, row, row) for table, row in references]
        changes.extend([self.book(order['id']), Mutation('operaciones.devoluciones_pedido', {'id': case['id']}, case, updated),
                        self.history(case['id'], 'COMPLETED', detail, stamp),
                        self.context.audit('devolucion', case['id'], 'administration.returns.settle')])
        self.context.transact(changes)
        return {'case': updated, 'items': self.lines(case['id'])}
