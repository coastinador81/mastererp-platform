"""Lectura de Pedidos con la conexión de MasterERP de la sesión de Uonify."""
import re

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from . import mastererp_store as store
from .erp_routes import NO_STORE, STATUS
from .google_drive_oauth import entitled
from .mastererp_api import read_orders, spaces
from .mastererp_config import load_mastererp_config
from .mastererp_oauth import can_read_orders
from .mastererp_types import ErpError

FILTERS = frozenset(('limit', 'sort', 'status', 'q', 'payment', 'node_id', 'date_from',
                     'date_to', 'after', 'after_id'))
MESSAGES = {
    'erp_reconnect': 'Vuelve a conectar tu cuenta de MasterERP.',
    'erp_not_linked': 'Tu cuenta aún no tiene acceso a MasterERP.',
    'erp_selection_required': 'Selecciona un espacio y una empresa.',
    'erp_changed': 'La empresa activa cambió. Actualiza la página.',
    'erp_denied': 'No tienes permiso para consultar pedidos en esta empresa.',
    'erp_not_found': 'El pedido no está disponible en esta empresa.',
    'erp_invalid': 'Revisa los filtros o el enlace del pedido.',
    'erp_unavailable': 'No pudimos consultar los pedidos. Inténtalo de nuevo.',
}


def detail_for_workspace(data):
    """Agrupa los importes históricos por moneda para la ficha de Uonify."""
    snapshot = data.get('payment_snapshot')
    if not isinstance(snapshot, dict):
        return data
    amounts, payment = {}, {}
    for key, value in snapshot.items():
        match = re.fullmatch(r'amount([A-Z]{3})', key)
        if match:
            amounts[match[1]] = value
        else:
            payment[key] = value
    return {**data, 'payment_snapshot': {**payment, 'amounts_by_currency': amounts}}


def routes(settings, database):
    router = APIRouter(prefix='/api/ecommerce')
    config = load_mastererp_config()

    @router.get('/v1/companies/{company}/orders')
    @router.get('/v1/companies/{company}/orders/{order_id}')
    def orders(request: Request, company: str, order_id: str | None = None):
        with database.connect() as connection:
            user = entitled(connection, request)
        credential = None
        try:
            credential = store.credential_provider(database, settings, user['id'])()
            if (credential.company_id != company
                    or credential.tenant_id != request.headers.get('x-tenant-id')):
                raise ErpError('erp_changed')
            context = spaces(config, credential, credential.tenant_id)['context']
            if not can_read_orders(context) or not any(item['id'] == company for item in context['companies']):
                raise ErpError('erp_denied')
            filters = {name: value for name, value in request.query_params.items() if name in FILTERS}
            data = read_orders(config, credential, order_id, filters if order_id is None else None)
            # La selección puede cambiar mientras responde la API de Pedidos.
            with database.connect() as connection:
                active = store.load(connection, user['id'])
            if (not active or active['status'] != 'connected' or str(active['tenant_id']) != credential.tenant_id
                    or str(active['company_id']) != credential.company_id
                    or store.refresh_fingerprint(active['refresh_encrypted']) != credential.fingerprint):
                raise ErpError('erp_changed')
            return JSONResponse(detail_for_workspace(data) if order_id else data, headers=NO_STORE)
        except ErpError as error:
            if credential and error.code in ('erp_reconnect', 'erp_not_linked'):
                status = 'reauthorize' if error.code == 'erp_reconnect' else 'not_linked'
                store.mark(database, user['id'], status, credential.fingerprint)
            return JSONResponse({'error': error.code, 'message': MESSAGES[error.code]},
                                status_code=STATUS[error.code], headers=NO_STORE)

    return router
