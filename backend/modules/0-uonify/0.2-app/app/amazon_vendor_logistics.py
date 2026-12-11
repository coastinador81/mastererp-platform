"""Logística Vendor: etiquetas de transporte, estado de los pedidos, avisos de envío (ASN) y confirmaciones.

Lectura (abierta para el usuario piloto con Vendor conectado):
- Etiquetas de transporte (Vendor Shipments v1, GetShipmentLabels): PDF en base64 que da Amazon.
- Estado de los pedidos de compra (Vendor Orders v1, getPurchaseOrdersStatus): confirmación y recepción por línea.
- Estado de una transacción enviada (Vendor Transaction Status v1, getTransaction).
Escritura (cerrada por defecto, como publicar fichas y A+; solo con amazon-vendor-publish-enabled en /run/uonify,
por orden expresa del dueño; una sola petición, nunca se reintenta):
- Confirmar pedidos (submitAcknowledgement), aviso de envío ASN (SubmitShipmentConfirmations) y crear o
  actualizar envíos para pedir recogida y etiquetas (SubmitShipments).
Roles de Amazon: «Inventory and Order Tracking» (y «Amazon Fulfillment» para escribir).
"""
from datetime import datetime, timezone
import json
import re
import httpx
from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, Request
from .amazon_catalog import AmazonCatalog, AmazonReadError, ORIGIN
from .amazon_store import PREFIXES, entitled, fail
from .amazon_vendor_listing import publish_enabled
from .amazon_vendor_operations import amount, iso, limit_calls, scalar, window

VENDOR_CODE = r'[A-Z0-9]{5}'
REFERENCE = r'[A-Za-z0-9._-]{1,100}'
MAX_LABEL_BYTES = 2_000_000
MAX_BODY_BYTES = 1_000_000
MAX_ITEMS = 100
CLOSED = 'Enviar datos de logística a Amazon está desactivado. Puedes consultar etiquetas y estados.'
# Ruta, clave de la lista en el cuerpo, campos obligatorios de cada elemento.
WRITES = {
    'acknowledgements': ('/vendor/orders/v1/acknowledgements', 'acknowledgements',
                         ('purchaseOrderNumber', 'sellingParty', 'acknowledgementDate', 'items')),
    'shipment-confirmations': ('/vendor/shipping/v1/shipmentConfirmations', 'shipmentConfirmations',
                               ('shipmentIdentifier', 'shipmentConfirmationType', 'shipmentConfirmationDate',
                                'sellingParty', 'shipFromParty', 'shipToParty', 'shippedItems')),
    'shipments': ('/vendor/shipping/v1/shipments', 'shipments',
                  ('vendorShipmentIdentifier', 'transactionType', 'transactionDate', 'sellingParty', 'shipFromParty',
                   'shipToParty')),
}


def party(value):
    return scalar(value.get('partyId')) if isinstance(value, dict) else None


def public_label(entry):
    info = entry.get('shipmentInformation') if isinstance(entry.get('shipmentInformation'), dict) else {}
    labels = entry.get('labelData') if isinstance(entry.get('labelData'), list) else []
    out = []
    for item in labels[:200]:
        if not isinstance(item, dict):
            continue
        label = item.get('label')
        ok = isinstance(label, str) and len(label) <= MAX_LABEL_BYTES and re.fullmatch(r'[A-Za-z0-9+/=\s]*', label)
        out.append({'sequence': scalar(item.get('labelSequenceNumber')), 'format': scalar(item.get('labelFormat')),
                    'carrier': scalar(item.get('carrierCode')), 'trackingId': scalar(item.get('trackingId')),
                    'label': label.replace('\n', '').replace(' ', '') if ok else None})
    vendor = info.get('vendorDetails') if isinstance(info.get('vendorDetails'), dict) else {}
    return {'created': scalar(entry.get('labelCreateDateTime')), 'reference': scalar(info.get('buyerReferenceNumber')),
            'shipmentId': scalar(vendor.get('vendorShipmentIdentifier')), 'vendorCode': party(vendor.get('sellingParty')),
            'warehouse': scalar(info.get('warehouseId')), 'shipTo': party(info.get('shipToParty')),
            'masterTrackingId': scalar(info.get('masterTrackingId')), 'shipMode': scalar(info.get('shipMode')),
            'total': scalar(info.get('totalLabelCount')), 'labels': out}


def public_status(order):
    items = order.get('itemStatus') if isinstance(order.get('itemStatus'), list) else []

    def item(i):
        ack = i.get('acknowledgementStatus') if isinstance(i.get('acknowledgementStatus'), dict) else {}
        rec = i.get('receivingStatus') if isinstance(i.get('receivingStatus'), dict) else {}
        return {'line': scalar(i.get('itemSequenceNumber')), 'asin': scalar(i.get('buyerProductIdentifier')),
                'vendorSku': scalar(i.get('vendorProductIdentifier')), 'netCost': amount(i.get('netCost')),
                'confirmation': scalar(ack.get('confirmationStatus')), 'accepted': amount(ack.get('acceptedQuantity')),
                'rejected': amount(ack.get('rejectedQuantity')), 'received': amount(rec.get('receivedQuantity')),
                'receiveStatus': scalar(rec.get('receiveStatus')), 'lastReceived': scalar(rec.get('lastReceiveDate'))}
    return {'purchaseOrderNumber': scalar(order.get('purchaseOrderNumber')), 'status': scalar(order.get('purchaseOrderStatus')),
            'date': scalar(order.get('purchaseOrderDate')), 'updated': scalar(order.get('lastUpdatedDate')),
            'vendorCode': party(order.get('sellingParty')), 'shipTo': party(order.get('shipToParty')),
            'items': [item(i) for i in items[:200] if isinstance(i, dict)]}


def check_write(kind, body):
    """Forma mínima antes de enviar: la lista que pide Amazon y sus campos obligatorios. El contenido lo juzga Amazon."""
    _, key, required = WRITES[kind]
    items = body.get(key) if isinstance(body, dict) else None
    if (set(body or {}) != {key} or not isinstance(items, list) or not 1 <= len(items) <= MAX_ITEMS
            or len(json.dumps(body)) > MAX_BODY_BYTES
            or any(not isinstance(i, dict) or any(f not in i for f in required) for i in items)):
        fail('invalid_request', 'Faltan datos obligatorios: %s.' % ', '.join(required))


class AmazonVendorLogistics(AmazonCatalog):
    def labels(self, start, end, shipment_id=None, reference=None, next_token=None):
        params = {'limit': 20, 'labelCreatedAfter': iso(start), 'labelCreatedBefore': iso(end), 'sortOrder': 'DESC'}
        for name, value in (('vendorShipmentIdentifier', shipment_id), ('buyerReferenceNumber', reference),
                            ('nextToken', next_token)):
            if value:
                params[name] = value
        payload = self._get('/vendor/shipping/v1/transportLabels', params, 'vendor_labels').get('payload') or {}
        items = payload.get('transportLabels') if isinstance(payload.get('transportLabels'), list) else []
        return {'labels': [public_label(i) for i in items if isinstance(i, dict)],
                'nextToken': scalar((payload.get('pagination') or {}).get('nextToken'), 4000)}

    def order_status(self, vendor_code, start, end, number=None, next_token=None):
        params = {'limit': 50, 'createdAfter': iso(start), 'createdBefore': iso(end), 'sortOrder': 'DESC',
                  'orderingVendorCode': vendor_code}
        for name, value in (('purchaseOrderNumber', number), ('nextToken', next_token)):
            if value:
                params[name] = value
        payload = self._get('/vendor/orders/v1/purchaseOrdersStatus', params, 'vendor_order_status').get('payload') or {}
        items = payload.get('ordersStatus') if isinstance(payload.get('ordersStatus'), list) else []
        return {'orders': [public_status(o) for o in items if isinstance(o, dict)],
                'nextToken': scalar((payload.get('pagination') or {}).get('nextToken'), 4000)}

    def transaction(self, transaction_id):
        data = self._get('/vendor/transactions/v1/transactions/' + transaction_id, {}, 'vendor_transaction')
        status = (data.get('payload') or {}).get('transactionStatus') or {}
        errors = (status.get('errors') or []) if isinstance(status, dict) else []
        return {'transactionId': transaction_id, 'status': scalar(status.get('status')) if isinstance(status, dict) else None,
                'errors': [{'code': scalar(e.get('code')), 'message': scalar(e.get('message'), 2000)}
                           for e in errors[:50] if isinstance(e, dict)]}

    def send(self, kind, body):
        """Una sola petición, sin reintentos: repetir un ASN o una confirmación crearía duplicados en Amazon."""
        if not self._access:
            raise AmazonReadError('not_authenticated')
        try:
            with httpx.Client(timeout=60, follow_redirects=False, transport=self.transport) as client:
                response = client.post(ORIGIN + WRITES[kind][0], json=body, headers={
                    'x-amz-access-token': self._access, 'user-agent': 'Uonify/0.1 (Language=Python)',
                    'x-amz-date': datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')})
        except httpx.HTTPError:
            raise AmazonReadError('vendor_write_outcome_unknown', 502) from None
        try:
            data = response.json()
        except ValueError:
            data = {}
        if response.status_code != 202:
            error = AmazonReadError('vendor_write_http_error', response.status_code)
            errors = data.get('errors') if isinstance(data, dict) else None
            error.issues = [scalar(e.get('message'), 2000) for e in errors if isinstance(e, dict)][:20] \
                if isinstance(errors, list) else []
            raise error
        transaction = (data.get('payload') or {}).get('transactionId') if isinstance(data, dict) else None
        return {'transactionId': scalar(transaction)}


def routes(settings, database, provider):
    router = APIRouter(prefix=PREFIXES['vendor'] + '/logistics')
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
            client = AmazonVendorLogistics(config)
            client.authenticate(cipher.decrypt(row['refresh_encrypted'].encode()).decode())
            return client
        except AmazonReadError as error:
            failure(error)
        except InvalidToken:
            fail('amazon_unavailable', 'Amazon no responde ahora. Vuelve a intentarlo en unos minutos.', 503)

    def failure(error):
        if error.code == 'lwa_refresh_http_error' and error.status in (400, 401):
            fail('amazon_vendor_reconnect', 'Vuelve a conectar tu cuenta de Amazon Vendor en Nexus.', 409)
        if error.code == 'vendor_write_outcome_unknown':
            fail('submission_outcome_unknown', 'No sabemos si Amazon lo recibió. Compruébalo en Vendor Central antes '
                 'de repetir.', 502)
        if error.status == 403:
            fail('amazon_vendor_permission', 'Amazon no da todavía este permiso a Uonify. Cuando Amazon lo apruebe, '
                 'vuelve a conectar Amazon Vendor en Nexus.', 403)
        if error.status in (400, 404):
            issues = getattr(error, 'issues', None) or []
            fail('amazon_rejected', issues[0] if issues else 'Amazon no acepta esta petición. Revisa los datos.', 400)
        fail('amazon_unavailable', 'Amazon no responde ahora. Vuelve a intentarlo en unos minutos.', 503)

    def call(client, method, *args):
        try:
            return getattr(client, method)(*args)
        except AmazonReadError as error:
            failure(error)

    def optional(value, pattern, what):
        if value is not None and (not re.fullmatch(pattern, value)):
            fail('invalid_request', '%s no es válido.' % what)
        return value

    def token(value):
        if value is not None and (len(value) > 4000 or any(ord(c) < 33 for c in value)):
            fail('invalid_request', 'La página pedida no es válida.')
        return value

    @router.get('/labels')
    def labels(request: Request, start: str | None = None, end: str | None = None, shipmentId: str | None = None,
               reference: str | None = None, nextToken: str | None = None):
        start_at, end_at = window(start, end)
        args = (optional(shipmentId, REFERENCE, 'El envío'), optional(reference, REFERENCE, 'La referencia'),
                token(nextToken))
        return call(session(request), 'labels', start_at, end_at, *args)

    @router.get('/order-status')
    def order_status(request: Request, vendorCode: str, start: str | None = None, end: str | None = None,
                     purchaseOrderNumber: str | None = None, nextToken: str | None = None):
        optional(vendorCode, VENDOR_CODE, 'El código de proveedor')
        start_at, end_at = window(start, end)
        return call(session(request), 'order_status', vendorCode, start_at, end_at,
                    optional(purchaseOrderNumber, r'[A-Za-z0-9]{1,20}', 'El pedido'), token(nextToken))

    @router.get('/transactions/{transaction_id}')
    def transaction(transaction_id: str, request: Request):
        optional(transaction_id, r'[A-Za-z0-9._-]{1,100}', 'La transacción')
        return call(session(request), 'transaction', transaction_id)

    @router.get('/write-status')
    def write_status(request: Request):
        with database.connect() as connection:
            entitled(connection, request)
        return {'writeEnabled': publish_enabled(settings)}

    def write(kind, body, request):
        if not publish_enabled(settings):
            fail('publish_disabled', CLOSED, 403)
        check_write(kind, body)
        return call(session(request), 'send', kind, body)

    @router.post('/acknowledgements')
    def acknowledgements(body: dict, request: Request):
        return write('acknowledgements', body, request)

    @router.post('/shipment-confirmations')
    def shipment_confirmations(body: dict, request: Request):
        return write('shipment-confirmations', body, request)

    @router.post('/shipments')
    def shipments(body: dict, request: Request):
        return write('shipments', body, request)

    return router
