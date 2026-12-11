"""EDI de Amazon Vendor: fichero de stock y precios (RETAIL_FEED), dentro de la misma conexión Vendor de Nexus.

Traído de la Lambda anterior uonify-edi (lambda_function.py, generate_txt). Amazon recibe este fichero por su
servidor EDI (SFTP, eu-sftp.amazonsedi.com) con credenciales propias de EDI, no con el permiso de la API.
Paso 1 (este módulo): preparar el fichero y devolverlo para revisarlo y descargarlo. No envía nada a Amazon.
El envío por SFTP llegará cerrado con amazon-vendor-publish-enabled, por orden expresa del dueño.
"""
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import re
from fastapi import APIRouter, Request
from pydantic import BaseModel
from .amazon_store import PREFIXES, entitled, fail

HEADER = ('ISBN|EAN|VENDOR_STOCK_ID|TITLE|QTY_ON_HAND|LIST_PRICE_EXCL_TAX|LIST_PRICE_INCL_TAX|COST_PRICE|DISCOUNT|'
          'ISO_CURRENCY_CODE')
VENDOR_CODE = r'[A-Z0-9]{5}'
CURRENCIES = ('EUR', 'GBP', 'PLN', 'SEK')
MAX_ROWS = 5000


class FeedRow(BaseModel):
    ean: str
    sku: str
    title: str = ''
    qty_on_hand: int
    price: str
    price_incl_tax: str | None = None


class FeedRequest(BaseModel):
    vendorCode: str
    currency: str = 'EUR'
    rows: list[FeedRow]


def gtin_ok(code):
    """EAN/GTIN de 8, 12, 13 o 14 cifras con dígito de control válido."""
    if not re.fullmatch(r'\d{8}|\d{12,14}', code):
        return False
    digits = [int(c) for c in code]
    total = sum(d * (3 if i % 2 == 0 else 1) for i, d in enumerate(reversed(digits[:-1])))
    return (10 - total % 10) % 10 == digits[-1]


def money(value, line, what):
    try:
        amount = Decimal(str(value).replace(',', '.'))
    except InvalidOperation:
        amount = None
    if amount is None or not amount.is_finite() or amount < 0 or amount > Decimal('1000000'):
        fail('invalid_request', 'Línea %d: el %s no es válido.' % (line, what))
    return '%.2f' % amount


def field(value):
    """El separador es «|»: se quita de los textos, igual que los saltos de línea."""
    return ' '.join(re.sub(r'[|\r\n\t]+', ' ', value).split())


def build_feed(body, today=None):
    if not re.fullmatch(VENDOR_CODE, body.vendorCode) or body.currency not in CURRENCIES:
        fail('invalid_request', 'Revisa el código de proveedor y la moneda.')
    if not 1 <= len(body.rows) <= MAX_ROWS:
        fail('invalid_request', 'El fichero necesita entre 1 y %d productos.' % MAX_ROWS)
    seen, lines = set(), [HEADER]
    for n, row in enumerate(body.rows, 1):
        ean, sku = row.ean.strip(), field(row.sku)
        if not gtin_ok(ean):
            fail('invalid_request', 'Línea %d: el EAN %s no es válido.' % (n, ean[:20]))
        if not 1 <= len(sku) <= 40 or ean in seen:
            fail('invalid_request', 'Línea %d: falta el SKU o el EAN está repetido.' % n)
        if not 0 <= row.qty_on_hand <= 1_000_000:
            fail('invalid_request', 'Línea %d: el stock no es válido.' % n)
        seen.add(ean)
        price = money(row.price, n, 'precio')
        incl = money(row.price_incl_tax, n, 'precio con IVA') if row.price_incl_tax else price
        lines.append('|'.join(('', ean, sku, field(row.title)[:250], str(row.qty_on_hand), price, incl, '', '',
                               body.currency)))
    day = (today or datetime.now(timezone.utc)).strftime('%Y%m%d')
    return {'fileName': 'RETAIL_FEED_%s_%s_01.TXT' % (body.vendorCode, day), 'rows': len(body.rows),
            'content': '\n'.join(lines) + '\n', 'sent': False}


def routes(settings, database):
    router = APIRouter(prefix=PREFIXES['vendor'] + '/edi')

    @router.post('/retail-feed/preview')
    def preview(body: FeedRequest, request: Request):
        """Prepara el fichero de stock y precios para revisarlo. No lo envía a Amazon."""
        with database.connect() as connection:
            user = entitled(connection, request)
        if str(user['id']) not in getattr(settings, 'amazon_vendor_pilot_user_ids', ()):
            fail('not_configured', 'Estamos preparando la conexión con Amazon. Aún no puedes usarla.', 503)
        return build_feed(body)

    return router
