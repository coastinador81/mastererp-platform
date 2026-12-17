"""Controlled historical-address correction, matching SQL contract 060."""
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from uuid import uuid4
from standard_serverless import Mutation, StorageConflict
from tenant_security.http import HttpError


def correct_address(repository, company, identifier, payload):
    context, storage = repository.context, repository.storage
    current = repository.order(company, identifier)
    context.require('erp.operations', 'operations.orders.address.correct')
    context.require('erp.operations', 'operations.orders.address.correct', current['sucursal_id'])
    if type(payload.get('version')) is not int or payload['version'] < 1:
        raise HttpError(400, 'Positive integer version required', code='invalid_request')
    address, reason = payload.get('address'), payload.get('reason')
    if (not isinstance(address, str) or not 5 <= len(address.strip()) <= 500
            or not isinstance(reason, str) or not 3 <= len(reason.strip()) <= 500):
        raise HttpError(400, 'Invalid address correction', code='invalid_request')
    try:
        if any(isinstance(payload.get(name), bool) for name in ('latitude', 'longitude')):
            raise ValueError()
        latitude, longitude = (Decimal(str(payload[name])) for name in ('latitude', 'longitude'))
        if not latitude.is_finite() or not longitude.is_finite() or not -90 <= latitude <= 90 or not -180 <= longitude <= 180:
            raise ValueError()
    except (InvalidOperation, ValueError, TypeError, KeyError):
        raise HttpError(400, 'Invalid address coordinates', code='invalid_request') from None
    if current['version'] != payload['version']:
        raise StorageConflict('Stale order version')
    if current['estado'] not in ('PENDING', 'CONFIRMED', 'PREPARING', 'READY') or current.get('ruta_ref') is not None:
        raise StorageConflict('Order address cannot be corrected in its current state')
    assigned = {row['id'] for row in storage.query('operaciones.rutas') if row['estado'] in ('ASSIGNED', 'IN_ROUTE')}
    if any(row['pedido_id'] == current['id'] and row['estado'] == 'PENDING' and row['ruta_id'] in assigned
           for row in storage.query('operaciones.ruta_paradas')):
        raise StorageConflict('Order already belongs to an assigned route')
    # Preflight the response's read permissions and control-plane dependencies
    # before the atomic write; a response must not newly deny a committed command.
    repository.get(company, identifier)
    stamp, event = datetime.now(timezone.utc).isoformat(), str(uuid4())
    snapshot = {**current['entrega_snapshot'], 'address': address.strip(), 'latitude': latitude, 'longitude': longitude}
    after = {**current, 'entrega_snapshot': snapshot, 'version': current['version'] + 1, 'actualizado_en': stamp}
    scope = {'tenant_id': storage.scope.tenant_id, 'empresa_id': storage.scope.company_id}
    context.transact([Mutation('operaciones.pedidos', {'id': current['id']}, current, after),
        Mutation('operaciones.pedido_eventos', {'id': event}, None, {**scope, 'id': event, 'pedido_id': current['id'],
            'estado_anterior': current['estado'], 'estado_nuevo': current['estado'], 'motivo': 'DELIVERY_ADDRESS_CORRECTED',
            'detalle': reason.strip(), 'actor_id': context.actor_id, 'correlation_id': context.correlation_id, 'creado_en': stamp}),
        context.audit('pedido', current['id'], 'operations.orders.address.correct')])
    return repository.get(company, identifier)
