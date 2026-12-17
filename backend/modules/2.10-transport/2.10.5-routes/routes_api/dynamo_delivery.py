"""Driver-owned delivery and failed-attempt commands, committed with route state."""
from copy import deepcopy
from datetime import datetime, timezone
from decimal import Decimal
import math
from uuid import UUID

from standard_serverless import StorageConflict
from tenant_security.http import HttpError


class DeliveryCommands:
    def linked_driver(self, company, permission='transport.deliveries.execute'):
        if str(UUID(str(company))) != self.storage.scope.company_id:
            raise PermissionError('Company differs from binding')
        self.context.require('erp.transport', permission)
        drivers = [row for row in self.storage.query('transporte.repartidores')
                   if row.get('usuario_id') == self.context.actor_id and row['estado'] == 'ACTIVE'
                   and row['acceso_estado'] == 'LINKED']
        if len(drivers) != 1:
            raise PermissionError('Linked driver required')
        return drivers[0]

    def driver_route(self, company):
        driver = self.linked_driver(company)
        rows = [row for row in self.storage.query('operaciones.rutas')
                if row.get('repartidor_id') == driver['id'] and not row.get('archivado_en')]
        rows.sort(key=lambda row: (str(row['fecha']), str(row['actualizado_en'])), reverse=True)
        active = [row for row in rows if row['estado'] in ('ASSIGNED', 'IN_ROUTE')]
        active.sort(key=lambda row: row['estado'] != 'IN_ROUTE')
        history = [row for row in rows if row['estado'] in ('COMPLETED', 'CANCELLED')][:50]
        return {'driver_id': driver['id'], 'route': self.project(active[0]) if active else None,
                'routes': [self.project(row) for row in history]}

    def start_driver_route(self, company):
        driver = self.linked_driver(company, 'transport.routes.start')
        rows = [row for row in self.storage.query('operaciones.rutas')
                if row.get('repartidor_id') == driver['id'] and row['estado'] in ('ASSIGNED', 'IN_ROUTE')
                and not row.get('archivado_en')]
        rows.sort(key=lambda row: (row['estado'] == 'IN_ROUTE', str(row['fecha']), str(row['actualizado_en'])), reverse=True)
        if not rows:
            raise StorageConflict('Assigned route required')
        row = rows[0]
        self.context.require('erp.transport', 'transport.routes.start', row['nodo_id'])
        if row['estado'] != 'IN_ROUTE':
            self.start_orders(row)
            self.change_route(row, estado='IN_ROUTE')
            self.finish(row['id'], 'transport.routes.start')
        return self.driver_route(company)

    @staticmethod
    def gps(evidence, destination):
        try:
            values = [evidence['latitude'], evidence['longitude'], evidence['accuracy_meters'],
                      destination['latitude'], destination['longitude']]
            if any(type(v) not in (int, float, Decimal) for v in values):
                raise ValueError()
            lat, lon, accuracy, dlat, dlon = map(float, values)
            if (not all(map(math.isfinite, (lat, lon, accuracy, dlat, dlon)))
                    or not -90 <= lat <= 90 or not -90 <= dlat <= 90
                    or not -180 <= lon <= 180 or not -180 <= dlon <= 180 or not 0 < accuracy <= 100):
                raise ValueError()
        except (ValueError, TypeError, KeyError):
            raise HttpError(400, 'Valid GPS evidence required', code='invalid_gps') from None
        a = math.sin(math.radians(dlat-lat)/2)**2 + math.cos(math.radians(lat))*math.cos(math.radians(dlat))*math.sin(math.radians(dlon-lon)/2)**2
        distance = 6371000 * 2 * math.asin(math.sqrt(min(1, max(0, a))))
        if distance > 250:
            raise HttpError(409, 'Delivery outside allowed radius', code='delivery_outside_radius')
        return Decimal(str(round(distance, 1)))

    def failed_return_pending(self, order):
        # A failed attempt consumes physical stock. It must go through receipt,
        # never directly onto a second route, even before the first receipt.
        return any(row['pedido_id'] == order['id'] and row['motivo'] == 'DELIVERY_FAILED'
                   and row['estado_anterior'] == 'OUT_FOR_DELIVERY' and row['estado_nuevo'] == 'READY'
                   for row in self.storage.query('operaciones.pedido_eventos'))

    def stop(self, company, identifier, order_id, payload):
        row = self.route(company, identifier, True)
        return self._stop(row, order_id, payload, driver=None)

    def deliver(self, company, identifier, order_id, payload):
        driver = self.linked_driver(company)
        row = self.required('operaciones.rutas', identifier)
        if row.get('repartidor_id') != driver['id']:
            raise PermissionError('Route does not belong to this driver')
        self.context.require('erp.transport', 'transport.deliveries.execute', row['nodo_id'])
        return self._stop(row, order_id, payload, driver)

    def _stop(self, row, order_id, payload, driver):
        order_id = str(UUID(str(order_id)))
        stop = next((r for r in self.stops(row['id']) if r['pedido_id'] == order_id), None)
        if stop is None:
            raise HttpError(404, 'Stop not found', code='not_found')
        if driver and stop['estado'] != 'PENDING':
            return {'route': self.project(row), 'route_completed': row['estado'] == 'COMPLETED', 'idempotent': True}
        status, evidence = payload.get('status'), deepcopy(payload.get('evidence', {}))
        if row['estado'] != 'IN_ROUTE' or row.get('archivado_en') or status not in ('DELIVERED', 'FAILED') or not isinstance(evidence, dict) or stop['estado'] != 'PENDING':
            raise StorageConflict('Invalid stop state')
        order = self.required('operaciones.pedidos', order_id)
        if order['estado'] != 'OUT_FOR_DELIVERY' or order.get('ruta_ref') != row['id']:
            raise StorageConflict('Order is not on this route')
        stamp = datetime.now(timezone.utc).isoformat()
        if status == 'FAILED':
            reason = evidence.get('reason')
            if not isinstance(reason, str) or not 1 <= len(reason.strip()) <= 500:
                raise HttpError(400, 'Failure reason required', code='failure_reason_required')
        elif driver:
            evidence.update(method='DRIVER_GPS', distance_meters=self.gps(evidence, order.get('entrega_snapshot', {})))
        if driver:
            evidence.update(driver_id=driver['id'], recorded_at=stamp)
        key = self.scope(ruta_id=row['id'], pedido_id=order_id)
        self.put('operaciones.ruta_paradas', stop, {**stop, 'estado': status, 'evidencia': evidence, 'actualizado_en': stamp}, key)
        target = 'DELIVERED' if status == 'DELIVERED' else 'READY'
        updated = {**order, 'estado': target, 'version': order['version'] + 1, 'actualizado_en': stamp}
        if status == 'FAILED':
            updated['ruta_ref'] = None
        self.put('operaciones.pedidos', order, updated)
        self.event(order, target, 'DELIVERY_FAILED' if status == 'FAILED' else 'DELIVERY_COMPLETED', evidence.get('reason'), stamp)
        completed = not any(s['estado'] == 'PENDING' for s in self.stops(row['id']))
        # Bump the route on every result, serializing concurrent stop outcomes.
        row = self.change_route(row, estado='COMPLETED' if completed else row['estado'])
        if completed:
            self.driver_available(row)
        self.finish(row['id'], 'transport.deliveries.execute' if driver else 'operations.routes.stop.complete')
        result = self.project(row)
        return {'route': result, 'route_completed': completed, 'idempotent': False} if driver else result
