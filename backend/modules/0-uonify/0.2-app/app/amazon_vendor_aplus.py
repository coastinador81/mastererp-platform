"""Contenido A+ de Amazon (A+ Content 2020-11-01) con la conexión Vendor de cada usuario.

Traído del servicio anterior uonify-api-vendor (amazon_aplus_content.py y routes/amazon_aplus.py), con el mismo
contrato /api/amazon/aplus/* que ya usa la pestaña A+ de la ficha. Cambios: el token es el de la conexión Vendor
del usuario (no uno global), Amazon ya no pide firma SigV4 y no hay reintentos en las escrituras.

- Lectura (list, search, detail, image-proxy): abierta para el usuario piloto con Vendor conectado.
- Escritura (subir imágenes, crear o actualizar el borrador, enlazar al ASIN y enviar a revisión): cerrada por
  defecto, igual que publicar fichas. Solo se abre con el fichero amazon-vendor-publish-enabled en /run/uonify,
  por orden expresa del dueño.
"""
import base64
import binascii
from datetime import datetime, timezone
import re
import time
from urllib.parse import parse_qs, quote, urlparse
import httpx
from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, Request
from pydantic import BaseModel
from .amazon_catalog import AmazonCatalog, AmazonReadError, ORIGIN, VENDOR_MARKETS
from .amazon_store import entitled, fail
from .amazon_vendor_listing import publish_enabled
from .security import digest

PREFIX = '/api/amazon/aplus'
BASE = '/aplus/2020-11-01'
UPLOADS = '/uploads/2020-11-01/uploadDestinations/aplus/2020-11-01/contentDocuments'
MEDIA = 'https://m.media-amazon.com/images/S/aplus-media-library-service-media/'
ASIN = r'[A-Z0-9]{10}'
KEY = r'[A-Za-z0-9._:-]{1,256}'
UPLOAD_ID = r'[A-Za-z0-9._/-]{1,300}'
MARKETPLACES = {marketplace: (market, locale) for market, (marketplace, locale) in VENDOR_MARKETS.items()}
MODULES = ('STANDARD_IMAGE_TEXT_OVERLAY', 'STANDARD_SINGLE_IMAGE_SPECS_DETAIL', 'STANDARD_FOUR_IMAGE_TEXT',
           'STANDARD_HEADER_IMAGE_TEXT')
CALLS_PER_MINUTE = 30
MAX_IMAGE_BYTES = 10_000_000
MAX_MODULES = 7
CLOSED = 'Enviar contenido A+ a Amazon está desactivado. Puedes preparar y revisar el A+ en Uonify.'


class SaveRequest(BaseModel):
    asin: str | None = None
    marketplace_id: str = VENDOR_MARKETS['ES'][0]
    country_code: str | None = None
    contentReferenceKey: str | None = None
    modules: list = []


class UploadRequest(BaseModel):
    contentType: str
    contentMD5: str
    marketplace_id: str = VENDOR_MARKETS['ES'][0]
    country_code: str | None = None


class S3Request(BaseModel):
    uploadUrl: str
    fileContent: str
    contentType: str
    contentMD5: str | None = None
    headers: dict = {}


def market_of(marketplace_id):
    if marketplace_id not in MARKETPLACES:
        fail('invalid_request', 'Esa tienda de Amazon no está disponible para Vendor.')
    return MARKETPLACES[marketplace_id]


def check(value, pattern, what):
    if not isinstance(value, str) or not re.fullmatch(pattern, value) or '..' in value:
        fail('invalid_request', 'Falta o no es válido: %s.' % what)
    return value


def clean(value):
    """Quita claves vacías, como hacía el servicio anterior: Amazon rechaza nulos y listas vacías."""
    if isinstance(value, dict):
        out = {k: clean(v) for k, v in value.items()}
        return {k: v for k, v in out.items() if v not in (None, '', [], {})}
    if isinstance(value, list):
        return [x for x in map(clean, value) if x not in (None, '', [], {})]
    return value


def image(fields):
    upload = fields.get('uploadDestinationId') or fields.get('imageUrl')
    if not isinstance(upload, str) or 'dummy' in upload or not re.fullmatch(UPLOAD_ID, upload):
        fail('aplus_image_missing', 'Cada módulo necesita una imagen subida a Amazon.')
    size = {'width': {'value': int(fields.get('width_px', 970)), 'units': 'pixels'},
            'height': {'value': int(fields.get('height_px', 300)), 'units': 'pixels'}}
    return {'uploadDestinationId': upload, 'altText': str(fields.get('altText') or 'Imagen')[:100],
            'imageCropSpecification': {'size': size}}


def text(value, size):
    return {'value': str(value)[:size]} if value else None


def module(item):
    """Un módulo de la pestaña A+ al formato de Amazon (mismo mapeo que el servicio anterior)."""
    kind, fields = item.get('type'), item.get('fields') or {}
    if kind not in MODULES or not isinstance(fields, dict):
        fail('invalid_request', 'Módulo A+ no permitido. Usa: %s.' % ', '.join(MODULES))
    if kind == 'STANDARD_IMAGE_TEXT_OVERLAY':
        body = {'textList': [{'value': str(fields['subheadline'])[:500]}]} if fields.get('subheadline') else None
        return {'contentModuleType': kind, 'standardImageTextOverlay': {'overlayColorType': 'DARK', 'block': {
            'image': image(fields), 'headline': text(fields.get('headline'), 70), 'body': body}}}
    if kind == 'STANDARD_SINGLE_IMAGE_SPECS_DETAIL':
        specs = [s for s in fields.get('specs') or [] if isinstance(s, dict) and s.get('label')][:8]
        return {'contentModuleType': kind, 'standardSingleImageSpecsDetail': {
            'image': image(fields), 'headline': text(fields.get('headline'), 70),
            'specificationListBlock': {'block': {'textList': [
                {'text': {'value': str(s['label'])[:100]}, 'position': n + 1} for n, s in enumerate(specs)]}}}}
    if kind == 'STANDARD_FOUR_IMAGE_TEXT':
        images, texts = fields.get('images') or [], fields.get('texts') or []
        blocks = {}
        for n in range(4):
            block = {}
            if len(images) > n:
                block['image'] = image({'uploadDestinationId': images[n]})
            if len(texts) > n and texts[n]:
                block['headline'] = text(texts[n], 160)
            blocks['block%d' % (n + 1)] = block
        if not any(blocks.values()):
            return None
        return {'contentModuleType': kind, 'standardFourImageText': blocks}
    return {'contentModuleType': kind, 'standardHeaderImageText': {'block': {
        'image': image(fields), 'headline': text(fields.get('headline'), 150)}}}


def document(asin, modules, locale):
    if not isinstance(modules, list) or not 1 <= len(modules) <= MAX_MODULES:
        fail('invalid_request', 'El A+ necesita entre 1 y %d módulos.' % MAX_MODULES)
    content = [m for m in (clean(module(m)) for m in modules if isinstance(m, dict)) if m]
    if not content:
        fail('invalid_request', 'El A+ no tiene módulos con contenido.')
    return {'contentDocument': {'contentType': 'EMC', 'name': asin, 'locale': locale.replace('_', '-'),
                                'contentModuleList': content}}


class AmazonVendorAplus(AmazonCatalog):
    def search(self, marketplace, asin, page_token=None):
        """Amazon no filtra por ASIN: devuelve todos los documentos y se filtran por nombre (= ASIN)."""
        params = {'marketplaceId': marketplace}
        if page_token:
            params['pageToken'] = page_token
        data = self._get(BASE + '/contentDocuments', params, 'aplus_search')
        records = data.get('contentMetadataRecords') if isinstance(data.get('contentMetadataRecords'), list) else []
        return {'contentMetadataRecords': [r for r in records if isinstance(r, dict)
                                           and (r.get('contentMetadata') or {}).get('name') == asin],
                'nextPageToken': data.get('nextPageToken')}

    def detail(self, marketplace, key):
        return self._get(BASE + '/contentDocuments/' + quote(key, safe=''), {
            'marketplaceId': marketplace, 'includedDataSet': 'CONTENTS,METADATA'}, 'aplus_detail')

    def published(self, marketplace, asin, locale):
        data = self._get(BASE + '/contentPublishRecords', {'marketplaceId': marketplace, 'asin': asin},
                         'aplus_publish_records')
        records = [r for r in data.get('publishRecordList') or [] if isinstance(r, dict)
                   and r.get('marketplaceId') == marketplace and r.get('asin') == asin]
        record = next((r for r in records if str(r.get('locale', '')).lower()[:2] == locale[:2]), None)
        record = record or (records[0] if records else None)
        if not record or not isinstance(record.get('contentReferenceKey'), str):
            return {'filtered': [], 'message': 'Este ASIN no tiene contenido A+ publicado en esta tienda.'}
        doc = self.detail(marketplace, record['contentReferenceKey'])
        return {'filtered': [{**doc, 'contentReferenceKey': record['contentReferenceKey']}],
                'contentType': record.get('contentType'), 'contentReferenceKey': record['contentReferenceKey']}

    def image(self, upload_id):
        url = MEDIA + upload_id.removeprefix('aplus-media-library-service-media/')
        response = self._request('GET', url, 'aplus_image', headers={'accept': 'image/*'})
        kind = response.headers.get('content-type', '')
        if not kind.startswith('image/') or len(response.content) > MAX_IMAGE_BYTES:
            raise AmazonReadError('invalid_aplus_image')
        return {'image': base64.b64encode(response.content).decode(), 'contentType': kind}

    def send(self, path, params, body, operation):
        """Una sola petición de escritura, sin reintentos: un reintento podría duplicar el borrador."""
        if not self._access:
            raise AmazonReadError('not_authenticated')
        try:
            with httpx.Client(timeout=60, follow_redirects=False, transport=self.transport) as client:
                response = client.post(ORIGIN + path, params=params, json=body, headers={
                    'x-amz-access-token': self._access, 'user-agent': 'Uonify/0.1 (Language=Python)',
                    'x-amz-date': datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')})
        except httpx.HTTPError:
            raise AmazonReadError(operation + '_outcome_unknown', 502) from None
        try:
            data = response.json()
        except ValueError:
            data = {}
        if response.status_code != 200:
            error = AmazonReadError(operation + '_http_error', response.status_code)
            errors = data.get('errors') if isinstance(data, dict) else None
            error.issues = [{'code': str(e.get('code', ''))[:100], 'message': str(e.get('message', ''))[:2000]}
                            for e in errors if isinstance(e, dict)][:50] if isinstance(errors, list) else []
            raise error
        return data if isinstance(data, dict) else {}

    def save(self, marketplace, key, payload):
        path = BASE + '/contentDocuments' + ('/' + quote(key, safe='') if key else '')
        return self.send(path, {'marketplaceId': marketplace}, payload, 'aplus_save')

    def link(self, marketplace, key, asin):
        return self.send(BASE + '/contentDocuments/%s/asins' % quote(key, safe=''), {'marketplaceId': marketplace},
                         {'asinSet': [asin]}, 'aplus_link')

    def submit(self, marketplace, key):
        return self.send(BASE + '/contentDocuments/%s/approvalSubmissions' % quote(key, safe=''),
                         {'marketplaceId': marketplace}, None, 'aplus_submit')

    def upload_destination(self, marketplace, content_type, md5):
        return self.send(UPLOADS, {'marketplaceIds': marketplace, 'contentMD5': md5, 'contentType': content_type},
                         None, 'aplus_upload')


def limit_calls(connection, user_id):
    bucket = digest('amazon-vendor-aplus:%s:%d' % (user_id, int(time.time()) // 60))
    row = connection.execute('''INSERT INTO request_limits VALUES (%s,1,now()+interval '2 minutes')
        ON CONFLICT (bucket) DO UPDATE SET hits=request_limits.hits+1 RETURNING hits''', (bucket,)).fetchone()
    if row['hits'] > CALLS_PER_MINUTE:
        fail('too_many_attempts', 'Has hecho varios intentos. Espera unos minutos y vuelve a probar.', 429)


def s3_target(url):
    parsed = urlparse(url)
    host = parsed.hostname or ''
    if parsed.scheme != 'https' or parsed.port not in (None, 443) or not host.endswith('.amazonaws.com'):
        fail('invalid_request', 'La dirección de subida no es de Amazon.')
    return parsed


def routes(settings, database, provider, transport=None):
    router = APIRouter(prefix=PREFIX)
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
            client = AmazonVendorAplus(config, transport=transport)
            client.authenticate(cipher.decrypt(row['refresh_encrypted'].encode()).decode())
            return client
        except AmazonReadError as error:
            failure(error)
        except InvalidToken:
            fail('amazon_unavailable', 'Amazon no responde ahora. Vuelve a intentarlo en unos minutos.', 503)

    def failure(error):
        if error.code == 'lwa_refresh_http_error' and error.status in (400, 401):
            fail('amazon_vendor_reconnect', 'Vuelve a conectar tu cuenta de Amazon Vendor en Nexus.', 409)
        if error.code.endswith('_outcome_unknown'):
            fail('submission_outcome_unknown', 'No sabemos si Amazon recibió el A+. Compruébalo en Vendor Central '
                 'antes de repetir.', 502)
        if error.status == 403:
            fail('amazon_vendor_permission', 'Amazon no deja usar A+ con esta conexión. Revisa los permisos en Nexus.',
                 403)
        if error.status in (400, 404):
            issues = getattr(error, 'issues', None) or []
            message = issues[0]['message'] if issues else 'Amazon no acepta esta petición de A+.'
            fail('amazon_rejected', message, 400)
        fail('amazon_unavailable', 'Amazon no responde ahora. Vuelve a intentarlo en unos minutos.', 503)

    def call(client, method, *args):
        try:
            return getattr(client, method)(*args)
        except AmazonReadError as error:
            failure(error)

    def writable():
        if not publish_enabled(settings):
            fail('publish_disabled', CLOSED, 403)

    @router.get('/list')
    def list_published(request: Request, asin: str, marketplace_id: str = VENDOR_MARKETS['ES'][0]):
        _, locale = market_of(marketplace_id)
        return call(session(request), 'published', marketplace_id, check(asin, ASIN, 'ASIN'), locale)

    @router.get('/search')
    def search(request: Request, asin: str, marketplace_id: str = VENDOR_MARKETS['ES'][0],
               page_token: str | None = None):
        market_of(marketplace_id)
        if page_token is not None and (len(page_token) > 4000 or any(ord(c) < 33 for c in page_token)):
            fail('invalid_request', 'La página pedida no es válida.')
        return call(session(request), 'search', marketplace_id, check(asin, ASIN, 'ASIN'), page_token)

    @router.get('/detail')
    def detail(request: Request, contentReferenceKey: str, marketplace_id: str = VENDOR_MARKETS['ES'][0]):
        market_of(marketplace_id)
        return call(session(request), 'detail', marketplace_id, check(contentReferenceKey, KEY, 'documento A+'))

    @router.get('/image-proxy')
    def image_proxy(request: Request, uploadDestinationId: str):
        return call(session(request), 'image', check(uploadDestinationId, UPLOAD_ID, 'imagen'))

    def save(body, request, link=False, submit=False):
        writable()
        _, locale = market_of(body.marketplace_id)
        key = check(body.contentReferenceKey, KEY, 'documento A+') if body.contentReferenceKey else None
        asin = check(body.asin, ASIN, 'ASIN')
        payload = document(asin, body.modules, locale)
        client = session(request)
        saved = call(client, 'save', body.marketplace_id, key, payload)
        key = key or saved.get('contentReferenceKey')
        if not isinstance(key, str):
            fail('amazon_unavailable', 'Amazon no devolvió el documento A+.', 502)
        result, warnings = {'contentReferenceKey': key, 'status': 'saved'}, []
        steps = [('link', link, (body.marketplace_id, key, asin)), ('submit', submit, (body.marketplace_id, key))]
        for step, wanted, args in steps:
            if not wanted:
                continue
            try:
                getattr(client, step)(*args)
                result['status'] = 'linked' if step == 'link' else 'submitted'
            except AmazonReadError as error:
                issues = getattr(error, 'issues', None) or []
                warnings.append({'step': step, 'message': 'El A+ quedó guardado como borrador, pero Amazon no aceptó '
                                 + ('enlazarlo al ASIN.' if step == 'link' else 'enviarlo a revisión.'),
                                 'details': issues[0]['message'] if issues else error.code})
                break
        return {**result, 'warnings': warnings} if warnings else result

    @router.post('/create')
    def create(body: SaveRequest, request: Request):
        body.contentReferenceKey = None
        return save(body, request)

    @router.put('/update')
    def update(body: SaveRequest, request: Request):
        if not body.contentReferenceKey:
            fail('invalid_request', 'Falta el documento A+ que quieres actualizar.')
        return save(body, request)

    @router.post('/create_link')
    def create_link(body: SaveRequest, request: Request):
        return save(body, request, link=True)

    @router.post('/create_publish')
    def create_publish(body: SaveRequest, request: Request):
        return save(body, request, link=True, submit=True)

    @router.post('/upload-destination')
    def upload_destination(body: UploadRequest, request: Request):
        writable()
        market_of(body.marketplace_id)
        if not re.fullmatch(r'image/(jpeg|png)', body.contentType) or not re.fullmatch(r'[A-Za-z0-9+/=]{16,64}',
                                                                                       body.contentMD5):
            fail('invalid_request', 'La imagen debe ser JPG o PNG.')
        data = call(session(request), 'upload_destination', body.marketplace_id, body.contentType, body.contentMD5)
        return data.get('payload', data)

    @router.post('/upload-to-s3')
    def upload_to_s3(body: S3Request, request: Request):
        writable()
        with database.connect() as connection:
            entitled(connection, request)
        parsed = s3_target(body.uploadUrl)
        try:
            raw = base64.b64decode(body.fileContent, validate=True)
        except (binascii.Error, ValueError):
            fail('invalid_request', 'La imagen no es válida.')
        if not raw or len(raw) > MAX_IMAGE_BYTES or not re.fullmatch(r'image/(jpeg|png)', body.contentType):
            fail('invalid_request', 'La imagen debe ser JPG o PNG de hasta 10 MB.')
        fields = {k: v[0] for k, v in parse_qs(parsed.query).items()}
        try:
            with httpx.Client(timeout=60, follow_redirects=False, transport=transport) as client:
                response = client.post('https://%s%s' % (parsed.hostname, parsed.path), data=fields,
                                       files={'file': (fields.get('key', 'image.jpg'), raw, body.contentType)})
        except httpx.HTTPError:
            fail('amazon_unavailable', 'No se pudo subir la imagen a Amazon. Vuelve a intentarlo.', 503)
        if response.status_code not in (200, 201, 204):
            fail('amazon_unavailable', 'Amazon no aceptó la imagen. Vuelve a intentarlo.', 502)
        return {'success': True, 'status': 'ok'}

    return router
