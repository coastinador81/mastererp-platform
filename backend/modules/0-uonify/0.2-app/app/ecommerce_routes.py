"""Operaciones de Ecommerce con la conexión de MasterERP de la sesión de Uonify."""
import re

import httpx

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from . import mastererp_store as store
from .erp_routes import NO_STORE, STATUS
from .onboarding import require_user as entitled
from .mastererp_api import TIMEOUT, http_client, read_orders, spaces, uuid_text
from .mastererp_config import load_mastererp_config
from .security import require_origin
from .mastererp_types import ErpError

FILTERS = frozenset(('limit', 'sort', 'status', 'q', 'payment', 'node_id', 'date_from',
                     'date_to', 'after', 'after_id', 'cursor'))
MESSAGES = {
    'erp_reconnect': 'Vuelve a iniciar sesión para renovar tu acceso a MasterERP.',
    'erp_not_linked': 'Tu cuenta aún no tiene acceso a MasterERP.',
    'erp_selection_required': 'Selecciona un espacio y una empresa.',
    'erp_changed': 'La empresa activa cambió. Actualiza la página.',
    'erp_denied': 'No tienes permiso para realizar esta operación en la empresa.',
    'erp_not_found': 'El pedido no está disponible en esta empresa.',
    'erp_invalid': 'Revisa los filtros o el enlace del pedido.',
    'erp_unavailable': 'No pudimos completar la operación en MasterERP.',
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


ID = r'[0-9a-fA-F-]{36}'
STORE_OPERATIONS = {
    'GET': rf'stores(?:/selection|/payment-providers|/{ID}/(?:domains|delivery-methods))?|delivery-methods',
    'POST': rf'stores|stores/{ID}/logo/upload-request',
    'PUT': rf'stores/selection|stores/{ID}/(?:domains|delivery-methods)',
    'PATCH': rf'stores/{ID}',
    'DELETE': rf'stores/{ID}',
}
CATALOG_RECORD = r'[A-Za-z0-9][A-Za-z0-9_.-]{0,127}'
CATALOG_COLLECTION = r'(?:products|catalog/(?:categories|attributes|brands|suppliers))'
CATALOG_OPERATIONS = {
    'GET': rf'{CATALOG_COLLECTION}(?:/{CATALOG_RECORD})?',
    'POST': rf'{CATALOG_COLLECTION}|products/{ID}/images/upload-request|catalog/categories/images/upload-request',
    'PATCH': rf'{CATALOG_COLLECTION}/{CATALOG_RECORD}',
}
OPERATIONS = {
    'GET': rf'preparations|drivers|nodes|routes(?:/{ID})?|orders/{ID}/returns|nodes/{ID}/inventory|finance/configuration',
    'POST': (
        rf'nodes(?:/{ID}/(?:archive|restore|transitions))?|routes(?:/{ID}/(?:archive|transitions))?'
        rf'|orders/bulk-transitions|orders/{ID}/(?:notes|transitions|address-corrections|pickup-completion'
        rf'|returns(?:/{ID}/(?:decision|receipt))?|preparation/(?:start|complete))'
    ),
    'PUT': rf'nodes/{ID}(?:/inventory/{ID}/stock)?|routes/{ID}/driver',
    'PATCH': rf'orders/{ID}/preparation/items/{ID}',
    'DELETE': rf'nodes/{ID}',
}


def require_active_selection(database, user_id, credential):
    with database.connect() as connection:
        active = store.load(connection, user_id)
    if (not active or active['status'] != 'connected' or str(active['tenant_id']) != credential.tenant_id
            or str(active['company_id']) != credential.company_id
            or store.refresh_fingerprint(active['refresh_encrypted']) != credential.fingerprint):
        raise ErpError('erp_changed')


def routes(settings, database):
    router = APIRouter()
    ecommerce = APIRouter(prefix='/api/ecommerce')
    config = load_mastererp_config()

    @ecommerce.get('/v1/companies/{company}/orders')
    @ecommerce.get('/v1/companies/{company}/orders/{order_id}')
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
            if ('digital_sales.ecommerce' not in context['modules']
                    or 'operations.orders.read' not in context['permissions']
                    or not any(item['id'] == company for item in context['companies'])):
                raise ErpError('erp_denied')
            filters = {name: value for name, value in request.query_params.items() if name in FILTERS}
            data = read_orders(config, credential, order_id, filters if order_id is None else None)
            # La selección puede cambiar mientras responde la API de Pedidos.
            require_active_selection(database, user['id'], credential)
            return JSONResponse(detail_for_workspace(data) if order_id else data, headers=NO_STORE)
        except ErpError as error:
            if credential and error.code in ('erp_reconnect', 'erp_not_linked'):
                status = 'reauthorize' if error.code == 'erp_reconnect' else 'not_linked'
                store.mark(database, user['id'], status, credential.fingerprint)
            return JSONResponse({'error': error.code, 'message': MESSAGES[error.code]},
                                status_code=STATUS[error.code], headers=NO_STORE)

    @ecommerce.api_route('/v1/companies/{company}/{operation:path}', methods=list(OPERATIONS))
    async def operation(request: Request, company: str, operation: str):
        store_operation = re.fullmatch(STORE_OPERATIONS.get(request.method, r'(?!)'), operation) is not None
        if uuid_text(company) is None or not (store_operation or re.fullmatch(OPERATIONS[request.method], operation)):
            raise HTTPException(405 if operation == "orders" else 404)
        catalog_inventory = bool(re.fullmatch(rf'nodes/{ID}/inventory(?:/{ID}/stock)?', operation))
        inventory_permission = ('catalog.inventory.read' if request.method == 'GET' else 'catalog.inventory.write') if catalog_inventory else None
        module = 'digital_sales.ecommerce' if store_operation else (
            'erp.catalog' if catalog_inventory else 'erp.finance' if operation == 'finance/configuration' else 'erp.operations')
        return await forward_request(request, company, '/v1/companies/' + company + '/' + operation,
                                     module, store_operation=store_operation,
                                     required_permission=inventory_permission,
                                     catalog_nodes=request.method == 'GET' and operation == 'nodes')

    @ecommerce.api_route('/v1/{operation:path}', methods=list(CATALOG_OPERATIONS))
    async def catalog_operation(request: Request, operation: str):
        company = request.headers.get('x-ecommerce-company-id', '')
        exchange_rate = request.method == 'GET' and operation == 'exchange-rates/current'
        if not exchange_rate and not re.fullmatch(CATALOG_OPERATIONS[request.method], operation):
            raise HTTPException(404)
        if uuid_text(company) is None:
            raise HTTPException(400, detail='Selecciona una empresa.')
        return await forward_request(request, company, '/v1/' + operation,
                                     'digital_sales.ecommerce' if exchange_rate else 'erp.catalog')

    async def forward_request(request, company, path, module, *, store_operation=False,
                              required_permission=None, catalog_nodes=False):
        if request.method != 'GET':
            require_origin(request, settings.origin)
        body = None
        if request.method != 'GET':
            if request.headers.get('content-type', '').split(';')[0] != 'application/json':
                raise HTTPException(415)
            body = bytearray()
            async for chunk in request.stream():
                body.extend(chunk)
                if len(body) > 256 * 1024:
                    raise HTTPException(413)
            body = bytes(body)
        return await run_in_threadpool(forward, request, company, path, module, body, store_operation,
                                      required_permission, catalog_nodes)

    def forward(request, company, path, module, body, store_operation, required_permission, catalog_nodes):
        with database.connect() as connection:
            user = entitled(connection, request)
        try:
            credential = store.credential_provider(database, settings, user['id'])()
            if credential.company_id != company or credential.tenant_id != request.headers.get('x-tenant-id'):
                raise ErpError('erp_changed')
            context = spaces(config, credential, credential.tenant_id)['context']
            if (catalog_nodes and module not in context['modules'] and 'erp.catalog' in context['modules']
                    and {'catalog.inventory.read', 'operations.nodes.read'}.issubset(context['permissions'])):
                module = 'erp.catalog'
            if ((module is not None and ('digital_sales.ecommerce' not in context['modules']
                    or module not in context['modules']))
                    or not any(item['id'] == company for item in context['companies'])):
                raise ErpError('erp_denied')
            if required_permission and required_permission not in context['permissions']:
                raise ErpError('erp_denied')
            if store_operation:
                permission = 'digital_sales.ecommerce.read' if request.method == 'GET' else 'digital_sales.ecommerce.write'
                if permission not in context['permissions']:
                    raise ErpError('erp_denied')
            headers = {
                'Authorization': 'Bearer ' + credential.access_token,
                'X-Tenant-Id': credential.tenant_id,
                'Accept': 'application/json',
            }
            if body is not None:
                headers['Content-Type'] = 'application/json'
                if key := request.headers.get('idempotency-key'):
                    headers['Idempotency-Key'] = key
            require_active_selection(database, user['id'], credential)
            # La API canónica valida permisos, versiones e idempotencia de cada acción.
            with http_client() as client:
                upstream = client.request(
                    request.method, config.admin_api + path,
                    params=request.query_params.multi_items(), content=body, headers=headers,
                    timeout=20.0 if module is None else TIMEOUT, follow_redirects=False,
                )
            if request.method == 'GET':
                require_active_selection(database, user['id'], credential)
            if upstream.status_code == 204:
                return Response(status_code=204, headers=NO_STORE)
            if upstream.status_code not in (200, 201, 202, 400, 401, 403, 404, 409, 422, 429):
                raise ErpError('erp_unavailable')
            data = upstream.json()
            if isinstance(data, dict) and isinstance(data.get('error'), dict):
                data = {**data, 'message': data['error'].get('message')}
            return JSONResponse(data, status_code=upstream.status_code, headers=NO_STORE)
        except (httpx.HTTPError, ValueError):
            return JSONResponse({'error': 'erp_unavailable', 'message': MESSAGES['erp_unavailable']},
                                status_code=503, headers=NO_STORE)
        except ErpError as error:
            return JSONResponse({'error': error.code, 'message': MESSAGES[error.code]},
                                status_code=STATUS[error.code], headers=NO_STORE)

    @router.api_route('/api/nexus/v1/companies/{company}/nexus/payment-providers{operation:path}',
                      methods=['GET', 'POST', 'DELETE'])
    async def nexus_operation(request: Request, company: str, operation: str):
        allowed = {
            'GET': r'(?:/(?:stripe|paypal)/connection)?',
            'POST': r'/(?:stripe/(?:onboarding(?:/complete)?|connection/resume)|paypal/(?:onboarding|connection/verify))',
            'DELETE': r'/(?:stripe|paypal)/connection',
        }
        if uuid_text(company) is None or re.fullmatch(allowed[request.method], operation) is None:
            raise HTTPException(404)
        return await forward_request(request, company,
            '/v1/companies/' + company + '/nexus/payment-providers' + operation, None,
            required_permission='uonify.connections.manage')

    router.include_router(ecommerce)
    return router
