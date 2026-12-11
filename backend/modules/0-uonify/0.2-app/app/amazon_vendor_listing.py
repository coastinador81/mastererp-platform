"""Alta de productos como proveedor (Vendor) con Listings Items 2021-08-01.

Para Vendor, Amazon solo acepta datos de producto (requirements LISTING_PRODUCT_ONLY) y el sellerId es el
código de proveedor de cada tienda (p. ej. ES, DE, FR, IT). Dos modos:
- validar: PUT con mode=VALIDATION_PREVIEW. Amazon revisa la ficha y devuelve sus errores sin crear nada.
- publicar: el mismo PUT sin mode. Cerrado por defecto: solo se abre con el fichero
  amazon-vendor-publish-enabled en /run/uonify, por orden expresa del dueño. Nunca se reintenta.
"""
from datetime import datetime, timezone
import json
import re
import time
from pathlib import Path
from urllib.parse import quote
import httpx
from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, Request
from pydantic import BaseModel
from .amazon_catalog import AmazonCatalog, AmazonReadError, ORIGIN, VENDOR_MARKETS
from .amazon_listings_provider import AmazonSubmissionUnknown
from .amazon_store import PREFIXES, entitled, fail
from .security import digest

REQUIREMENTS = 'LISTING_PRODUCT_ONLY'
VENDOR_CODE = r'[A-Z0-9]{5}'
PRODUCT_TYPE = r'[A-Z0-9_]{1,100}'
ATTRIBUTE = r'[a-z][a-z0-9_]{0,150}'
PUBLISH_FLAG = 'amazon-vendor-publish-enabled'
CALLS_PER_MINUTE = 20
MAX_BODY_BYTES = 200_000
MAX_ISSUES = 100
MAX_REQUIRED = 200


class ListingRequest(BaseModel):
    market: str
    vendorCode: str
    sku: str
    productType: str
    attributes: dict


def valid_sku(sku):
    return isinstance(sku, str) and 1 <= len(sku) <= 40 and re.fullmatch(r'[A-Za-z0-9._-]+', sku) is not None


def check_listing(body):
    """Valida la forma antes de llamar a Amazon. El contenido lo juzga Amazon."""
    if (body.market not in VENDOR_MARKETS or not re.fullmatch(VENDOR_CODE, body.vendorCode)
            or not valid_sku(body.sku) or not re.fullmatch(PRODUCT_TYPE, body.productType)
            or not body.attributes or len(json.dumps(body.attributes)) > MAX_BODY_BYTES
            or any(not isinstance(k, str) or not re.fullmatch(ATTRIBUTE, k) or not isinstance(v, list) or not v
                   for k, v in body.attributes.items())):
        fail('invalid_request', 'La ficha no es válida: revisa mercado, código de proveedor, SKU, tipo y atributos.')


def public_issue(issue):
    if not isinstance(issue, dict):
        return None
    names = issue.get('attributeNames')
    return {'code': str(issue.get('code', ''))[:100], 'message': str(issue.get('message', ''))[:2000],
            'severity': str(issue.get('severity', ''))[:20],
            'attributeNames': [str(n)[:150] for n in names][:20] if isinstance(names, list) else []}


class AmazonVendorListings(AmazonCatalog):
    def product_types(self, market, keywords):
        marketplace, locale = VENDOR_MARKETS[market]
        data = self._get('/definitions/2020-09-01/productTypes', {
            'marketplaceIds': marketplace, 'keywords': keywords, 'locale': locale}, 'vendor_product_types')
        items = data.get('productTypes')
        if not isinstance(items, list):
            raise AmazonReadError('invalid_vendor_product_types_json')
        return [{'name': i['name'], 'displayName': str(i.get('displayName') or i['name'])[:200]}
                for i in items[:50] if isinstance(i, dict) and isinstance(i.get('name'), str)
                and re.fullmatch(PRODUCT_TYPE, i['name'])]

    def requirements(self, market, vendor_code, product_type):
        marketplace, locale = VENDOR_MARKETS[market]
        definition = self._get('/definitions/2020-09-01/productTypes/' + quote(product_type), {
            'sellerId': vendor_code, 'marketplaceIds': marketplace, 'productTypeVersion': 'LATEST',
            'requirements': REQUIREMENTS, 'requirementsEnforced': 'ENFORCED', 'locale': locale},
            'vendor_definition')
        raw, _ = self.download_schema(definition.get('schema', {}))
        schema = json.loads(raw)
        props = schema.get('properties') if isinstance(schema.get('properties'), dict) else {}
        required = [n for n in schema.get('required', []) if isinstance(n, str)][:MAX_REQUIRED]
        return {'productType': product_type, 'market': market, 'requirements': REQUIREMENTS,
                'required': [{'name': n, 'title': str((props.get(n) or {}).get('title') or n)[:200]}
                             for n in required]}

    def put(self, market, vendor_code, sku, product_type, attributes, preview):
        """Un solo PUT. En vista previa Amazon responde VALID o INVALID y no crea nada."""
        if not self._access:
            raise AmazonReadError('not_authenticated')
        marketplace, locale = VENDOR_MARKETS[market]
        params = {'marketplaceIds': marketplace, 'issueLocale': locale, 'includedData': 'issues'}
        if preview:
            params['mode'] = 'VALIDATION_PREVIEW'
        path = '/listings/2021-08-01/items/%s/%s' % (quote(vendor_code, safe=''), quote(sku, safe=''))
        body = {'productType': product_type, 'requirements': REQUIREMENTS, 'attributes': attributes}
        try:
            with httpx.Client(timeout=30, follow_redirects=False, transport=self.transport) as client:
                response = client.put(ORIGIN + path, params=params, json=body, headers={
                    'x-amz-access-token': self._access, 'user-agent': 'Uonify/0.1 (Language=Python)',
                    'x-amz-date': datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')})
        except (httpx.HTTPError, TypeError, ValueError):
            if preview:
                raise AmazonReadError('validation_network_error') from None
            raise AmazonSubmissionUnknown('submission_outcome_unknown') from None
        receipt = response.headers.get('x-amzn-requestid')
        if response.status_code >= 500 and not preview:
            raise AmazonSubmissionUnknown('submission_outcome_unknown', response.status_code)
        try:
            data = response.json()
        except ValueError:
            data = None
        if response.status_code != 200:
            error = AmazonReadError('submission_http_error', response.status_code)
            errors = data.get('errors') if isinstance(data, dict) else None
            error.issues = [i for i in map(public_issue, errors) if i][:MAX_ISSUES] if isinstance(errors, list) else []
            raise error
        allowed = ('VALID', 'INVALID') if preview else ('ACCEPTED', 'INVALID')
        if not isinstance(data, dict) or data.get('status') not in allowed or not isinstance(data.get('issues', []), list):
            if preview:
                raise AmazonReadError('invalid_validation_json')
            raise AmazonSubmissionUnknown('submission_outcome_unknown')
        return {'status': data['status'], 'submissionId': data.get('submissionId'),
                'issues': [i for i in map(public_issue, data.get('issues', [])) if i][:MAX_ISSUES],
                'requestId': receipt}


def publish_enabled(settings):
    return (Path(settings.secrets_directory) / PUBLISH_FLAG).is_file()


def limit_calls(connection, user_id):
    bucket = digest('amazon-vendor-listing:%s:%d' % (user_id, int(time.time()) // 60))
    row = connection.execute('''INSERT INTO request_limits VALUES (%s,1,now()+interval '2 minutes')
        ON CONFLICT (bucket) DO UPDATE SET hits=request_limits.hits+1 RETURNING hits''', (bucket,)).fetchone()
    if row['hits'] > CALLS_PER_MINUTE:
        fail('too_many_attempts', 'Has hecho varios intentos. Espera unos minutos y vuelve a probar.', 429)


def routes(settings, database, provider):
    router = APIRouter(prefix=PREFIXES['vendor'] + '/listings')
    config, cipher = provider.config, Fernet(settings.encryption_key)

    def session(request):
        """Usuario piloto con Vendor conectado: devuelve el lector ya autenticado."""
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
            listings = AmazonVendorListings(config)
            listings.authenticate(cipher.decrypt(row['refresh_encrypted'].encode()).decode())
            return listings
        except AmazonReadError as error:
            if error.code == 'lwa_refresh_http_error' and error.status in (400, 401):
                fail('amazon_vendor_reconnect', 'Vuelve a conectar tu cuenta de Amazon Vendor en Nexus.', 409)
            fail('amazon_unavailable', 'Amazon no responde ahora. Vuelve a intentarlo en unos minutos.', 503)
        except InvalidToken:
            fail('amazon_unavailable', 'Amazon no responde ahora. Vuelve a intentarlo en unos minutos.', 503)

    def amazon_failure(error):
        if error.status == 403:
            fail('vendor_code_denied', 'Amazon no deja usar ese código de proveedor con tu conexión. '
                 'Revisa el código de esa tienda en Vendor Central.', 403)
        if error.status in (400, 404) and getattr(error, 'issues', None):
            return {'status': 'INVALID', 'submissionId': None, 'issues': error.issues, 'requestId': None}
        if error.status == 404:
            fail('product_type_not_found', 'Amazon no tiene ese tipo de producto en esa tienda.', 404)
        fail('amazon_unavailable', 'Amazon no responde ahora. Vuelve a intentarlo en unos minutos.', 503)

    @router.get('/product-types')
    def product_types(request: Request, keywords: str, market: str = 'ES'):
        if market not in VENDOR_MARKETS or not re.fullmatch(r'[\w ,.-]{2,80}', keywords):
            fail('invalid_request', 'La búsqueda no es válida.')
        listings = session(request)
        try:
            return {'market': market, 'productTypes': listings.product_types(market, keywords)}
        except AmazonReadError as error:
            return amazon_failure(error)

    @router.get('/product-types/{product_type}')
    def requirements(product_type: str, request: Request, vendorCode: str, market: str = 'ES'):
        if (market not in VENDOR_MARKETS or not re.fullmatch(PRODUCT_TYPE, product_type)
                or not re.fullmatch(VENDOR_CODE, vendorCode)):
            fail('invalid_request', 'La solicitud no es válida.')
        listings = session(request)
        try:
            return listings.requirements(market, vendorCode, product_type)
        except AmazonReadError as error:
            return amazon_failure(error)

    def submit(body, request, preview):
        check_listing(body)
        if not preview and not publish_enabled(settings):
            fail('publish_disabled', 'Publicar en Amazon está desactivado. Solo se puede validar la ficha.', 403)
        listings = session(request)
        try:
            result = listings.put(body.market, body.vendorCode, body.sku, body.productType, body.attributes, preview)
        except AmazonSubmissionUnknown:
            fail('submission_outcome_unknown', 'No sabemos si Amazon recibió la ficha. Comprueba en Vendor Central '
                 'antes de repetir.', 502)
        except AmazonReadError as error:
            result = amazon_failure(error)
        return {'mode': 'validation' if preview else 'publish', 'market': body.market, 'sku': body.sku, **result}

    @router.post('/validate')
    def validate(body: ListingRequest, request: Request):
        return submit(body, request, True)

    @router.post('/publish')
    def publish(body: ListingRequest, request: Request):
        return submit(body, request, False)

    @router.get('/publish-status')
    def publish_status(request: Request):
        with database.connect() as connection:
            entitled(connection, request)
        return {'publishEnabled': publish_enabled(settings)}

    return router
