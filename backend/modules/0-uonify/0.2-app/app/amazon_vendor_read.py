"""Lectura Amazon Vendor desde Nexus: un ASIN con summaries y vendorDetails. Solo GET a Amazon."""
import re
import time
from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, Request
from .security import digest
from .amazon_catalog import AmazonCatalog, AmazonReadError, VENDOR_MARKETS
from .amazon_store import PREFIXES, entitled, fail

MAX_ENTRIES = 8
# Lecturas por cuenta y minuto, con su propio cubo: no comparte el de los inicios de sesión y OAuth.
READS_PER_MINUTE = 30
# Lista blanca de lo que llega al navegador (D-PROTECCIÓN). Fuera quedan los códigos que identifican al
# proveedor (manufacturerCode, manufacturerCodeParent, brandCode) y los identificadores de mercado:
# mostrarlos es decisión del dueño.
SUMMARY_FIELDS = ('itemName', 'brand', 'manufacturer', 'modelNumber', 'partNumber', 'color', 'size', 'style',
                  'packageQuantity', 'releaseDate', 'itemClassification', 'websiteDisplayGroupName',
                  'browseClassification')
VENDOR_FIELDS = ('productGroup', 'productCategory', 'productSubcategory', 'replenishmentCategory')
SCALARS = (str, int, float, bool)


def safe(value):
    if isinstance(value, SCALARS):
        return value
    if isinstance(value, dict) and all(isinstance(v, SCALARS) for v in value.values()):
        return {k: v for k, v in value.items() if k in ('displayName', 'value', 'classificationId')}
    return None


def entries(data, key, fields):
    value = data.get(key)
    items = [item for item in value if isinstance(item, dict)][:MAX_ENTRIES] if isinstance(value, list) else []
    return [{name: safe(item[name]) for name in fields if name in item and safe(item[name]) is not None}
            for item in items]


def limit_reads(connection, user_id):
    bucket = digest('amazon-vendor-read:%s:%d' % (user_id, int(time.time()) // 60))
    row = connection.execute('''INSERT INTO request_limits VALUES (%s,1,now()+interval '2 minutes')
        ON CONFLICT (bucket) DO UPDATE SET hits=request_limits.hits+1 RETURNING hits''', (bucket,)).fetchone()
    if row['hits'] > READS_PER_MINUTE:
        fail('too_many_attempts', 'Has hecho varios intentos. Espera unos minutos y vuelve a probar.', 429)


def routes(settings, database, provider):
    # Ninguna llamada de este módulo escribe en Amazon: Catalog Items 2022-04-01 es de lectura.
    router = APIRouter(prefix=PREFIXES['vendor'])
    config, cipher = provider.config, Fernet(settings.encryption_key)

    @router.get('/catalog/{asin}')
    def item(asin: str, request: Request, market: str = 'ES'):
        if not re.fullmatch(r'[A-Z0-9]{10}', asin) or market not in VENDOR_MARKETS:
            fail('invalid_request', 'La solicitud no es válida.')
        with database.connect() as connection:
            user = entitled(connection, request)
            if not config.ready or str(user['id']) not in getattr(settings, 'amazon_vendor_pilot_user_ids', ()):
                fail('not_configured', 'Estamos preparando la conexión con Amazon. Aún no puedes autorizarla.', 503)
            row = connection.execute('SELECT refresh_encrypted FROM amazon_vendor_connections WHERE user_id=%s',
                                     (user['id'],)).fetchone()
            if row:
                limit_reads(connection, user['id'])
        # La conexión a la base se cierra antes de llamar a Amazon.
        if not row:
            fail('amazon_vendor_not_connected', 'Conecta tu cuenta de Amazon Vendor en Nexus para leer tu catálogo.', 409)
        try:
            reader = AmazonCatalog(config)
            reader.authenticate(cipher.decrypt(row['refresh_encrypted'].encode()).decode())
            data = reader.vendor_catalog_item(asin, market)
        except AmazonReadError as error:
            if error.code == 'lwa_refresh_http_error' and error.status in (400, 401):
                # Amazon ya no acepta la llave (p. ej., el permiso se revocó en Vendor Central).
                fail('amazon_vendor_reconnect', 'Vuelve a conectar tu cuenta de Amazon Vendor en Nexus.', 409)
            if error.status == 404:
                fail('item_not_found', 'Amazon no tiene ese ASIN en este mercado.', 404)
            fail('amazon_unavailable', 'No podemos leer tu catálogo de Amazon ahora. Vuelve a intentarlo.', 503)
        except InvalidToken:
            fail('amazon_unavailable', 'No podemos leer tu catálogo de Amazon ahora. Vuelve a intentarlo.', 503)
        return {'asin': asin, 'market': market, 'summaries': entries(data, 'summaries', SUMMARY_FIELDS),
                'vendorDetails': entries(data, 'vendorDetails', VENDOR_FIELDS)}

    return router
