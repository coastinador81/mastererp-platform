"""Lectura de la operativa Vendor: pedidos de compra, envíos e informes de Retail Analytics. Solo lectura.

- Pedidos (Vendor Orders v1, getPurchaseOrders) y envíos (Vendor Shipments v1, GetShipmentDetails): rol
  «Inventory and Order Tracking».
- Informes de Retail Analytics (Reports 2021-06-30, GET_VENDOR_*): rol «Brand Analytics». Pedir un informe
  solo crea una petición de lectura en Amazon; no cambia nada de la cuenta.
Nunca se llama a submitAcknowledgement, SubmitShipments, SubmitShipmentConfirmations ni a submitInvoices.
"""
from datetime import datetime, timedelta, timezone
import gzip
import json
import re
import time
import httpx
from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, Request
from pydantic import BaseModel
from .amazon_catalog import AmazonCatalog, AmazonReadError, VENDOR_MARKETS
from .amazon_store import PREFIXES, entitled, fail
from .security import digest

CALLS_PER_MINUTE = 30
MAX_DAYS = 31
MAX_ROWS = 500
MAX_REPORT_BYTES = 30_000_000
REPORTS = {
    'GET_VENDOR_SALES_REPORT': {'reportPeriod': True, 'distributorView': True, 'sellingProgram': True},
    'GET_VENDOR_TRAFFIC_REPORT': {'reportPeriod': True},
    'GET_VENDOR_INVENTORY_REPORT': {'reportPeriod': True, 'distributorView': True, 'sellingProgram': True},
    'GET_VENDOR_NET_PURE_PRODUCT_MARGIN_REPORT': {'reportPeriod': True},
    'GET_VENDOR_FORECASTING_REPORT': {'sellingProgram': True, 'noDates': True},
}
PERIODS = ('DAY', 'WEEK', 'MONTH', 'QUARTER', 'YEAR')
STATUSES = ('IN_QUEUE', 'IN_PROGRESS', 'DONE', 'CANCELLED', 'FATAL')


class ReportRequest(BaseModel):
    market: str
    reportType: str
    reportPeriod: str = 'WEEK'
    start: str | None = None
    end: str | None = None


def day(value, name):
    try:
        return datetime.strptime(value, '%Y-%m-%d').replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        fail('invalid_request', 'La fecha «%s» no es válida (AAAA-MM-DD).' % name)


def window(start, end):
    """Intervalo de días cerrado y acotado, para no pedir de golpe años de datos."""
    now = datetime.now(timezone.utc)
    end_at = day(end, 'hasta') + timedelta(days=1) if end else now
    start_at = day(start, 'desde') if start else end_at - timedelta(days=7)
    if start_at >= end_at or end_at - start_at > timedelta(days=MAX_DAYS) or end_at > now + timedelta(days=1):
        fail('invalid_request', 'Elige un intervalo de hasta %d días que no termine en el futuro.' % MAX_DAYS)
    return start_at, min(end_at, now)


def iso(value):
    return value.strftime('%Y-%m-%dT%H:%M:%SZ')


def scalar(value, size=200):
    return value if isinstance(value, (int, float, bool)) or value is None else str(value)[:size]


def amount(value):
    return {'amount': scalar(value.get('amount')), 'unit': scalar(value.get('unitOfMeasure') or value.get('currencyCode'))} \
        if isinstance(value, dict) else None


def public_order(order):
    details = order.get('orderDetails') if isinstance(order.get('orderDetails'), dict) else {}
    items = details.get('items') if isinstance(details.get('items'), list) else []
    party = lambda key: scalar((details.get(key) or {}).get('partyId')) if isinstance(details.get(key), dict) else None
    return {'purchaseOrderNumber': scalar(order.get('purchaseOrderNumber')), 'state': scalar(order.get('purchaseOrderState')),
            'date': scalar(details.get('purchaseOrderDate')), 'type': scalar(details.get('purchaseOrderType')),
            'vendorCode': party('sellingParty'), 'shipTo': party('shipToParty'),
            'deliveryWindow': scalar(details.get('deliveryWindow')), 'shipWindow': scalar(details.get('shipWindow')),
            'items': [{'asin': scalar(i.get('amazonProductIdentifier')), 'vendorSku': scalar(i.get('vendorProductIdentifier')),
                       'quantity': amount(i.get('orderedQuantity')), 'netCost': amount(i.get('netCost'))}
                      for i in items[:200] if isinstance(i, dict)]}


def public_shipment(shipment):
    party = lambda key: scalar((shipment.get(key) or {}).get('partyId')) if isinstance(shipment.get(key), dict) else None
    orders = shipment.get('purchaseOrders') if isinstance(shipment.get('purchaseOrders'), list) else []
    return {'shipmentId': scalar(shipment.get('vendorShipmentIdentifier')), 'type': scalar(shipment.get('transactionType')),
            'reference': scalar(shipment.get('buyerReferenceNumber')), 'status': scalar(shipment.get('currentShipmentStatus')),
            'statusDate': scalar(shipment.get('currentshipmentStatusDate')), 'created': scalar(shipment.get('shipmentCreateDate')),
            'vendorCode': party('sellingParty'), 'shipTo': party('shipToParty'),
            'purchaseOrders': [scalar(o.get('purchaseOrderNumber')) for o in orders[:100] if isinstance(o, dict)]}


def trim_report(data):
    """Cabecera del informe y las primeras filas de cada lista, sin anidar más allá de lo que trae Amazon."""
    if not isinstance(data, dict):
        raise AmazonReadError('invalid_report_document')
    out, rows = {}, {}
    for key, value in data.items():
        if isinstance(value, list):
            rows[key] = {'total': len(value), 'rows': value[:MAX_ROWS]}
        else:
            out[key] = value
    return {'header': out, 'tables': rows}


class AmazonVendorOperations(AmazonCatalog):
    def purchase_orders(self, vendor_code, start, end, next_token=None):
        params = {'limit': 50, 'createdAfter': iso(start), 'createdBefore': iso(end), 'sortOrder': 'DESC',
                  'includeDetails': 'true', 'orderingVendorCode': vendor_code}
        if next_token:
            params['nextToken'] = next_token
        payload = self._get('/vendor/orders/v1/purchaseOrders', params, 'vendor_orders').get('payload') or {}
        orders = payload.get('orders') if isinstance(payload.get('orders'), list) else []
        return {'orders': [public_order(o) for o in orders if isinstance(o, dict)],
                'nextToken': scalar((payload.get('pagination') or {}).get('nextToken'), 4000)}

    def shipments(self, start, end, next_token=None):
        params = {'limit': 50, 'createdAfter': iso(start), 'createdBefore': iso(end), 'sortOrder': 'DESC'}
        if next_token:
            params['nextToken'] = next_token
        payload = self._get('/vendor/shipping/v1/shipments', params, 'vendor_shipments').get('payload') or {}
        items = payload.get('shipments') if isinstance(payload.get('shipments'), list) else []
        return {'shipments': [public_shipment(s) for s in items if isinstance(s, dict)],
                'nextToken': scalar((payload.get('pagination') or {}).get('nextToken'), 4000)}

    def _post(self, path, body, operation):
        if not self._access:
            raise AmazonReadError('not_authenticated')
        response = self._request('POST', 'https://sellingpartnerapi-eu.amazon.com' + path, operation, json=body, headers={
            'x-amz-access-token': self._access, 'user-agent': 'Uonify/0.1 (Language=Python)',
            'x-amz-date': datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')})
        try:
            data = response.json()
        except ValueError:
            raise AmazonReadError('invalid_' + operation + '_json') from None
        if not isinstance(data, dict):
            raise AmazonReadError('invalid_' + operation + '_json')
        return data

    def create_report(self, report_type, market, options, start=None, end=None):
        body = {'reportType': report_type, 'marketplaceIds': [VENDOR_MARKETS[market][0]], 'reportOptions': options}
        if start and end:
            body['dataStartTime'], body['dataEndTime'] = iso(start), iso(end)
        report_id = self._post('/reports/2021-06-30/reports', body, 'create_report').get('reportId')
        if not isinstance(report_id, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,100}', report_id):
            raise AmazonReadError('invalid_create_report_json')
        return report_id

    def report(self, report_id):
        data = self._get('/reports/2021-06-30/reports/' + report_id, {}, 'get_report')
        status = data.get('processingStatus')
        result = {'reportId': report_id, 'reportType': scalar(data.get('reportType')),
                  'status': status if status in STATUSES else 'UNKNOWN',
                  'dataStartTime': scalar(data.get('dataStartTime')), 'dataEndTime': scalar(data.get('dataEndTime'))}
        document = data.get('reportDocumentId')
        if status == 'DONE' and isinstance(document, str) and re.fullmatch(r'[A-Za-z0-9._-]{1,200}', document):
            result['document'] = trim_report(self.report_document(document))
        return result

    def report_document(self, document_id):
        info = self._get('/reports/2021-06-30/documents/' + document_id, {}, 'get_report_document')
        url = info.get('url')
        if not isinstance(url, str) or not url.startswith('https://') or '.amazonaws.com/' not in url:
            raise AmazonReadError('invalid_report_document_url')
        # URL firmada de S3: sin credenciales SP-API ni redirecciones; tamaño acotado.
        with httpx.Client(timeout=60, follow_redirects=False, transport=self.transport) as client:
            response = client.get(url)
        if response.status_code != 200 or len(response.content) > MAX_REPORT_BYTES:
            raise AmazonReadError('report_document_download_error', response.status_code)
        raw = response.content
        if info.get('compressionAlgorithm') == 'GZIP':
            raw = gzip.decompress(raw)
            if len(raw) > MAX_REPORT_BYTES * 4:
                raise AmazonReadError('report_too_large')
        try:
            return json.loads(raw)
        except ValueError:
            raise AmazonReadError('invalid_report_document') from None


def limit_calls(connection, user_id):
    bucket = digest('amazon-vendor-ops:%s:%d' % (user_id, int(time.time()) // 60))
    row = connection.execute('''INSERT INTO request_limits VALUES (%s,1,now()+interval '2 minutes')
        ON CONFLICT (bucket) DO UPDATE SET hits=request_limits.hits+1 RETURNING hits''', (bucket,)).fetchone()
    if row['hits'] > CALLS_PER_MINUTE:
        fail('too_many_attempts', 'Has hecho varios intentos. Espera unos minutos y vuelve a probar.', 429)


def report_options(body):
    spec = REPORTS.get(body.reportType)
    if not spec or body.market not in VENDOR_MARKETS or body.reportPeriod not in PERIODS:
        fail('invalid_request', 'El informe pedido no es válido.')
    options = {}
    if spec.get('reportPeriod'):
        options['reportPeriod'] = body.reportPeriod
    if spec.get('distributorView'):
        options['distributorView'] = 'MANUFACTURING'
    if spec.get('sellingProgram'):
        options['sellingProgram'] = 'RETAIL'
    return options, spec.get('noDates', False)


def routes(settings, database, provider):
    router = APIRouter(prefix=PREFIXES['vendor'])
    config, cipher = provider.config, Fernet(settings.encryption_key)

    def session(request):
        with database.connect() as connection:
            user = entitled(connection, request)
            if not config.ready or str(user['id']) not in getattr(settings, 'amazon_vendor_pilot_user_ids', ()):
                fail('not_configured', 'Estamos preparando la conexión con Amazon. Aún no puedes usarla.', 503)
            row = connection.execute('SELECT refresh_encrypted FROM amazon_vendor_connections WHERE user_id=%s',
                                     (user['id'],)).fetchone()
            if row:
                limit_calls(connection, user['id'])
        if not row:
            fail('amazon_vendor_not_connected', 'Conecta tu cuenta de Amazon Vendor en Nexus.', 409)
        try:
            reader = AmazonVendorOperations(config)
            reader.authenticate(cipher.decrypt(row['refresh_encrypted'].encode()).decode())
            return reader
        except AmazonReadError as error:
            failure(error)
        except InvalidToken:
            fail('amazon_unavailable', 'Amazon no responde ahora. Vuelve a intentarlo en unos minutos.', 503)

    def failure(error):
        if error.code == 'lwa_refresh_http_error' and error.status in (400, 401):
            fail('amazon_vendor_reconnect', 'Vuelve a conectar tu cuenta de Amazon Vendor en Nexus.', 409)
        if error.status == 403:
            fail('amazon_vendor_permission', 'Amazon no da todavía este permiso a Uonify. Cuando Amazon lo apruebe, '
                 'vuelve a conectar Amazon Vendor en Nexus.', 403)
        if error.status in (400, 404):
            fail('amazon_rejected', 'Amazon no acepta esta consulta. Revisa las fechas o el código de proveedor.', 400)
        fail('amazon_unavailable', 'Amazon no responde ahora. Vuelve a intentarlo en unos minutos.', 503)

    def token(value):
        if value is not None and (len(value) > 4000 or any(ord(c) < 33 for c in value)):
            fail('invalid_request', 'La página pedida no es válida.')
        return value

    @router.get('/purchase-orders')
    def purchase_orders(request: Request, vendorCode: str, start: str | None = None, end: str | None = None,
                        nextToken: str | None = None):
        if not re.fullmatch(r'[A-Z0-9]{5}', vendorCode):
            fail('invalid_request', 'El código de proveedor no es válido.')
        start_at, end_at = window(start, end)
        reader = session(request)
        try:
            return reader.purchase_orders(vendorCode, start_at, end_at, token(nextToken))
        except AmazonReadError as error:
            failure(error)

    @router.get('/shipments')
    def shipments(request: Request, start: str | None = None, end: str | None = None, nextToken: str | None = None):
        start_at, end_at = window(start, end)
        reader = session(request)
        try:
            return reader.shipments(start_at, end_at, token(nextToken))
        except AmazonReadError as error:
            failure(error)

    @router.post('/reports')
    def create_report(body: ReportRequest, request: Request):
        options, no_dates = report_options(body)
        start_at, end_at = (None, None) if no_dates else window(body.start, body.end)
        reader = session(request)
        try:
            return {'reportId': reader.create_report(body.reportType, body.market, options, start_at, end_at)}
        except AmazonReadError as error:
            failure(error)

    @router.get('/reports/{report_id}')
    def report(report_id: str, request: Request):
        if not re.fullmatch(r'[A-Za-z0-9_-]{1,100}', report_id):
            fail('invalid_request', 'El informe pedido no es válido.')
        reader = session(request)
        try:
            return reader.report(report_id)
        except AmazonReadError as error:
            failure(error)
        except (OSError, EOFError, gzip.BadGzipFile):
            fail('amazon_unavailable', 'No hemos podido leer el informe de Amazon. Vuelve a intentarlo.', 503)

    return router
