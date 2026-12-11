"""Tabla de precios de Google en código, versionada en git (S4).

Decisión del dueño del 20-11 (EST-S-ENCENDIDO-20261120, punto 4) con la forma del veredicto de consultor-google
del 29-11 (Q4): la tabla vive en el código, no en la base ni en un fichero que se recarga. Son pocos precios de
LISTA de Google, iguales para todo cliente (cada cliente paga a Google desde su proyecto), y tocan la puerta del
dinero. Por eso cada cambio de cifra es un PR con el veto de consultor-google y la revisión de REA, atado a un
commit y desplegado por el dueño. «Al día» no es un reloj de 24 h: es git, más una vigilancia que avise si Google
cambia la página (pieza aparte; aún no existe).

Cada cifra lleva su fuente (la página oficial), la fecha de la observación con evidencia, esa evidencia (la
captura y lo que la corrobora) y su unidad. Lo que no tiene evidencia no está, y su máximo falla cerrado. Hoy la
tabla cubre lo que pide la cotización del vídeo de 8 s: Veo 3.1 Fast a 720p con audio, Cloud Storage en
us-central1 (la única región donde escribe el clip, creative_clips_only_bucket) y el Transcoder, cuya línea vale
0 en el clip. Además, Veo 3.1 a 720p con audio, que ya estaba en creative_pricing: documentado y sin cobro real
(el precio solo lo admite en planos de texto de 4 s). Imagen, Omni, Lyria y voz no están: sus máximos fallan
cerrados (creative_google_generation_costs).

La huella (`price_table_sha256()`) es el sha256 canónico de TODA la tabla: cifras, fuentes, evidencias, el cambio
a euros y la vigencia de la cotización. Los validadores de coste piden esa huella, la de la versión vigente, en
lugar de una captura de menos de 24 h. La cotización sigue caducando pronto (`QUOTE_TTL`) y la aprobación la
revalida contra la huella vigente (creative_execution_ledger.approve_composite_quote).

La versión vigente se monta al importar el módulo y, si no valida, el import se para con lo que falla
(`_current_or_stop`): una errata en la tabla para el arranque y la CI, que importa app.main y los workers en
ci/pruebas_imagen.sh, en vez de dejar sin precio cada cotización sin ningún error ni log (hallazgo M1).

Nada de esto sale al navegador (D-PROTECCIÓN): ni USD, ni huellas, ni fuentes. Solo el máximo en € de la tarjeta.
Módulo puro: sin red, sin base y sin leer ficheros.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import ROUND_CEILING, Decimal, InvalidOperation
from hashlib import sha256
import json
import re

from .creative_google_capabilities import ModelId

SCHEMA_VERSION = 1
GENERATIVE_AI_PRICING_URL = (
    'https://cloud.google.com/gemini-enterprise-agent-platform/generative-ai/pricing')
STORAGE_PRICING_URL = 'https://cloud.google.com/storage/pricing'
TRANSCODER_PRICING_URL = 'https://cloud.google.com/transcoder/pricing'
GCS_LOCATION = 'us-central1'
_HASH = re.compile(r'[0-9a-f]{64}\Z')
_CENT = Decimal('0.01')

# Huellas (sha256 del contenido guardado) de las capturas del 28-10-2026 de las páginas oficiales. consultor-google
# comprobó el 29-10 que el fichero de tarifas con el que se cobró el primer clip casaba con ellas
# (platform/docs/conocimiento/revisiones/20261028-XRAY-VIVA-POBLADA-PASO-B-VEREDICTO.md, parte B). Las capturas ya
# no se conservan (el generador de octubre se perdió): queda su huella.
_GENERATIVE_AI_PAGE_28_10 = '4263225a1fc2af0047c406a0f4523b7196cd6ae3271d9ac93b4d3b1c09bd3a98'
_STORAGE_PAGE_28_10 = '17b00b189f512d78124c903a33b5a9d4f06dc0838e4faa60f4873e5840841b34'
_TRANSCODER_PAGE_28_10 = 'c8c54b1eb1442d9bca5c7cdf1e39b7aa9595465f55662c49ced1198433f62507'
_CRAFT_ATTESTATION_28_10 = 'b1b0875d64d19eec263137f4ad3f900e741b5f6094adab0c916855b7849a1525'
# Capturas del 10-12-2026 (hilo «Activar vídeo, imagen, voz y música en Estudio»): la página de precios de IA
# generativa (redirige a model-garden/pricing) y la de Cloud Text-to-Speech, guardadas en la carpeta del proyecto
# (estudio/evidencias-precios/). Una sola captura por página: las filas de Veo pasan a esta captura, que repite sus
# cifras (Veo 3.1 Fast 720p con audio, 0,10; Veo 3.1, 0,40).
_GENERATIVE_AI_PAGE_10_12 = '594a98b99468588269304b029fbc8239de47a0a29981610a939df99db8ff654d'
TTS_PRICING_URL = 'https://cloud.google.com/text-to-speech/pricing'
_TTS_PAGE_10_12 = '655423a74b0c9058f52f599ac3095132a58d82f79f004e99369ee32acd5089a3'


@dataclass(frozen=True)
class TablePrice:
    """Un precio de lista de Google con su procedencia: `usd` es el precio por `unit`."""
    key: str
    usd: Decimal
    unit: str
    source: str
    observed_at: str
    evidence: str
    evidence_sha256: str


@dataclass(frozen=True)
class TableAttestation:
    """Evidencia sin precio de Google: lo que Uonify afirma de un coste suyo."""
    key: str
    statement: str
    observed_at: str
    evidence_sha256: str


@dataclass(frozen=True)
class TableExchange:
    """El cambio a euros del máximo que ve el cliente: explícito, fijo y con redondeo al alza al céntimo."""
    eur_per_usd: Decimal
    source: str
    observed_at: str
    evidence: str


VEO_AUDIO_720P = 'veo_audio_720p_usd_per_second/'
VEO_FAST = VEO_AUDIO_720P + ModelId.VEO_31_FAST.value
VEO_STANDARD = VEO_AUDIO_720P + ModelId.VEO_31.value
GCS_STORAGE = 'gcs_standard_usd_per_gib_month/' + GCS_LOCATION
GCS_CLASS_A = 'gcs_class_a_usd_per_1000_operations/' + GCS_LOCATION
GCS_CLASS_B = 'gcs_class_b_usd_per_1000_operations/' + GCS_LOCATION
GCS_TRANSFER = 'gcs_transfer_usd_per_gib/' + GCS_LOCATION
TRANSCODER_HD = 'transcoder_hd_usd_per_output_minute'
IMAGE_INPUT = 'gemini_image_input_usd_per_million_tokens/'
IMAGE_TEXT_OUTPUT = 'gemini_image_text_output_usd_per_million_tokens/'
IMAGE_OUTPUT_1K = 'gemini_image_1k_output_usd_per_image/'
LYRIA_CLIP = 'lyria_30s_clip_usd_per_clip/'
CHIRP_HD = 'cloud_tts_chirp3_hd_usd_per_million_characters'
# Tokens que Google cuenta por cada imagen de ENTRADA de Nano Banana 2.1 (nota [4] de la página del 10-12).
IMAGE_INPUT_TOKENS_PER_IMAGE = {ModelId.NANO_BANANA_21.value: 1120, ModelId.NANO_BANANA_3.value: 1120,
                                ModelId.NANO_BANANA_2_LITE.value: 1120}

_VEO_UNIT = 'USD por segundo de vídeo generado: 720p, con audio y una sola muestra'
_STORAGE_EVIDENCE = (
    'Captura de la página de precios de Cloud Storage del 28-10 (huella), comprobada por consultor-google el '
    '29-10 y usada en el cobro real del 31-10. La ficha cloud-storage.md §5 no pudo leer la página (se pinta con '
    'JavaScript): la cifra la respalda solo esa captura.')

PRICES = (
    TablePrice(
        VEO_FAST, Decimal('0.10'), _VEO_UNIT, GENERATIVE_AI_PRICING_URL, '2026-12-10',
        'Fila «Veo 3.1 Fast · vídeo + audio · 720p: $0.10» (ficha vertex-veo.md §5; en código desde el 18-10; '
        'revisada por consultor-google el 22-10). La página dice «/ 1 count»: el cobro real del 31-10 (un solo '
        'cargo, ≈0,82 €, por un clip de 8 s) corrobora que es por segundo (consultor-google, 29-11, Q1). La '
        'captura del 10-12 repite la cifra.',
        _GENERATIVE_AI_PAGE_10_12),
    TablePrice(
        VEO_STANDARD, Decimal('0.40'), _VEO_UNIT, GENERATIVE_AI_PRICING_URL, '2026-12-10',
        'Fila «Veo 3.1 · vídeo + audio · 720p/1080p: $0.40» (ficha vertex-veo.md §5; consultor-google, 22-10). '
        'Sin cobro real: creative_pricing solo la admite en planos de texto de 4 s (veto del 29-11, Q3). La '
        'captura del 10-12 repite la cifra.',
        _GENERATIVE_AI_PAGE_10_12),
    TablePrice(
        IMAGE_INPUT + ModelId.NANO_BANANA_21.value, Decimal('1.50'),
        'USD por millón de tokens de entrada (texto o imagen), región global, nivel estándar',
        GENERATIVE_AI_PRICING_URL, '2026-12-10',
        'Fila «Gemini Nano Banana 2.1 · Input (text, image, video) · Global · $1.50» de la captura del 10-12. Cada '
        'imagen de entrada cuenta 1120 tokens (nota [4]).', _GENERATIVE_AI_PAGE_10_12),
    TablePrice(
        IMAGE_TEXT_OUTPUT + ModelId.NANO_BANANA_21.value, Decimal('7.50'),
        'USD por millón de tokens de texto de salida (respuesta y razonamiento), región global',
        GENERATIVE_AI_PRICING_URL, '2026-12-10',
        'Fila «Gemini Nano Banana 2.1 · Text output (response and reasoning) · Global · $7.50» de la captura del '
        '10-12.', _GENERATIVE_AI_PAGE_10_12),
    TablePrice(
        IMAGE_OUTPUT_1K + ModelId.NANO_BANANA_21.value, Decimal('0.034'),
        'USD por imagen de salida a 1K (unos 1 MP), región global',
        GENERATIVE_AI_PRICING_URL, '2026-12-10',
        'Nota [4] de la captura del 10-12: «Nano Banana 2.1 charges … 1120 tokens ($0.034) for 1K». Cuadra con la '
        'fila «Image Output · Global · $30.00» por millón de tokens (1120 × 30 / 1.000.000 = 0,0336).',
        _GENERATIVE_AI_PAGE_10_12),
    TablePrice(
        IMAGE_INPUT + ModelId.NANO_BANANA_3.value, Decimal('1.50'),
        'USD por millón de tokens de entrada (texto o imagen), región global, nivel estándar',
        GENERATIVE_AI_PRICING_URL, '2026-12-10',
        'Fila «Gemini Nano Banana 3 · Input · Global · $1.50» de la página de Vertex del 10-12 (hilo de modelos, prueba de humo '
        'superada). Cada imagen de entrada cuenta 1120 tokens.', _GENERATIVE_AI_PAGE_10_12),
    TablePrice(
        IMAGE_TEXT_OUTPUT + ModelId.NANO_BANANA_3.value, Decimal('7.50'),
        'USD por millón de tokens de texto de salida (respuesta y razonamiento), región global',
        GENERATIVE_AI_PRICING_URL, '2026-12-10',
        'Fila «Gemini Nano Banana 3 · Text output · Global · $7.50» de la página de Vertex del 10-12.',
        _GENERATIVE_AI_PAGE_10_12),
    TablePrice(
        IMAGE_OUTPUT_1K + ModelId.NANO_BANANA_3.value, Decimal('0.034'),
        'USD por imagen de salida a 1K (unos 1 MP), región global',
        GENERATIVE_AI_PRICING_URL, '2026-12-10',
        'Fila «Gemini Nano Banana 3 · Image output · Global · $30.00» por millón de tokens; 1K = 1120 tokens (1120 × 30 / '
        '1.000.000 = 0,0336).', _GENERATIVE_AI_PAGE_10_12),
    TablePrice(
        IMAGE_INPUT + ModelId.NANO_BANANA_2_LITE.value, Decimal('0.25'),
        'USD por millón de tokens de entrada (texto o imagen), región global, nivel estándar',
        GENERATIVE_AI_PRICING_URL, '2026-12-10',
        'Fila «Nano Banana 2 Lite (gemini-3.1-flash-lite-image) · Input · Global · $0.25» de la página de Vertex del 10-12 (hilo de modelos, prueba de humo '
        'superada). Cada imagen de entrada cuenta 1120 tokens.', _GENERATIVE_AI_PAGE_10_12),
    TablePrice(
        IMAGE_TEXT_OUTPUT + ModelId.NANO_BANANA_2_LITE.value, Decimal('1.50'),
        'USD por millón de tokens de texto de salida (respuesta y razonamiento), región global',
        GENERATIVE_AI_PRICING_URL, '2026-12-10',
        'Fila «Nano Banana 2 Lite (gemini-3.1-flash-lite-image) · Text output · Global · $1.50» de la página de Vertex del 10-12.',
        _GENERATIVE_AI_PAGE_10_12),
    TablePrice(
        IMAGE_OUTPUT_1K + ModelId.NANO_BANANA_2_LITE.value, Decimal('0.034'),
        'USD por imagen de salida a 1K (unos 1 MP), región global',
        GENERATIVE_AI_PRICING_URL, '2026-12-10',
        'Fila «Nano Banana 2 Lite (gemini-3.1-flash-lite-image) · Image output · Global · $30.00» por millón de tokens; 1K = 1120 tokens (1120 × 30 / '
        '1.000.000 = 0,0336).', _GENERATIVE_AI_PAGE_10_12),
    TablePrice(
        LYRIA_CLIP + ModelId.LYRIA_3.value, Decimal('0.04'),
        'USD por clip de música de 30 s', GENERATIVE_AI_PRICING_URL, '2026-12-10',
        'Fila «Lyria 3 · 30 second music clip generation · $0.04 / 1 count» de la captura del 10-12.',
        _GENERATIVE_AI_PAGE_10_12),
    TablePrice(
        CHIRP_HD, Decimal('30'), 'USD por millón de caracteres sintetizados con voces Chirp 3: HD',
        TTS_PRICING_URL, '2026-12-10',
        'Fila «Chirp 3: HD voices · US$30 per 1 million characters» de la captura del 10-12 de la página de '
        'Cloud Text-to-Speech. El primer millón de caracteres del mes es gratis; se cotiza sin él (al alza).',
        _TTS_PAGE_10_12),
    TablePrice(GCS_STORAGE, Decimal('0.020'), 'USD por GiB y mes, clase Standard, us-central1',
               STORAGE_PRICING_URL, '2026-10-28', _STORAGE_EVIDENCE, _STORAGE_PAGE_28_10),
    TablePrice(GCS_CLASS_A, Decimal('0.005'), 'USD por 1.000 operaciones de clase A, us-central1',
               STORAGE_PRICING_URL, '2026-10-28', _STORAGE_EVIDENCE, _STORAGE_PAGE_28_10),
    TablePrice(GCS_CLASS_B, Decimal('0.0004'), 'USD por 1.000 operaciones de clase B, us-central1',
               STORAGE_PRICING_URL, '2026-10-28', _STORAGE_EVIDENCE, _STORAGE_PAGE_28_10),
    TablePrice(GCS_TRANSFER, Decimal('0.14'),
               'USD por GiB de salida a internet desde Cloud Storage, us-central1 (margen conservador)',
               STORAGE_PRICING_URL, '2026-10-28',
               _STORAGE_EVIDENCE + ' SKU: salida de red a internet desde Cloud Storage us-central1 (el vídeo sale '
               'del GCS del cliente hacia el backend en AWS y hacia su Drive). La tarifa de lista para Norteamérica '
               'es 0,12 USD por GiB en el primer tramo, y el primer GiB del mes es gratis (consultor-google, 29-11, '
               'Q2): 0,14 es un margen conservador a propósito, no la tarifa de lista. REA (28-10, punto D) también '
               'la tiene por conservadora.', _STORAGE_PAGE_28_10),
    TablePrice(
        TRANSCODER_HD, Decimal('0.03'), 'USD por minuto de salida HD (de 1280x720 a 1920x1080)',
        TRANSCODER_PRICING_URL, '2026-10-28',
        'Captura del 28-10 (huella) y ficha transcoder.md (HD: $0,03 por minuto de salida). En el clip la línea '
        'vale 0,00: no transcodifica.', _TRANSCODER_PAGE_28_10),
)
CRAFT_CLIP = TableAttestation(
    'craft_render/clip',
    'El clip sin montaje no corre Craft: su línea de proceso vale 0,00 (REA, 28-10, punto B).',
    '2026-10-28', _CRAFT_ATTESTATION_28_10)
EUR_PER_USD = TableExchange(
    Decimal('1.00'),
    'Veredicto de consultor-google del 28-10 (20261028-VEREDICTO-PRICING-WIRING-Y-MONTAJE.md); hasta S4 era '
    '_EUR_PER_USD de creative_clips_only_quote_route.',
    '2026-10-28',
    'Cambio fijo: es conservador mientras 1 USD valga menos de 1 €, porque entonces el máximo en € no queda por '
    'debajo del real. Se redondea al alza al céntimo. Si el dólar pasara a valer más que el euro, se sube aquí '
    'por PR.')
# Vigencia de UNA cotización, no de la tabla: la tabla vale mientras esté en git. Es la ventana que daba el
# generador del operador (+23 h), la del cobro real del 31-10. Ojo al acortarla: la adopción del clip
# (storage_adopt) también exige la cotización vigente al reclamarse (creative_execution_coordinator,
# claim_creative_step), así que un «Crear» al final de una ventana corta podría cobrar y no entregar.
QUOTE_TTL = timedelta(hours=23)


@dataclass(frozen=True)
class PriceTable:
    prices: tuple[TablePrice, ...]
    craft: TableAttestation
    exchange: TableExchange
    quote_ttl: timedelta
    sha256: str
    valid: bool

    def price(self, key: str) -> TablePrice | None:
        return next((item for item in self.prices if item.key == key), None)


def _text(value) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _day(value) -> bool:
    try:
        return isinstance(value, str) and date.fromisoformat(value).isoformat() == value
    except ValueError:
        return False


def _amount(value) -> bool:
    return (isinstance(value, Decimal) and value.is_finite() and value > 0
            and value.as_tuple().exponent >= -9)


def _price_ok(item) -> bool:
    return (isinstance(item, TablePrice) and _text(item.key) and _amount(item.usd)
            and _text(item.unit) and _text(item.evidence) and _day(item.observed_at)
            and isinstance(item.source, str) and item.source.startswith('https://cloud.google.com/')
            and isinstance(item.evidence_sha256, str) and _HASH.fullmatch(item.evidence_sha256) is not None)


def _integrity_problem(prices, craft, exchange, quote_ttl) -> str:
    """Forma de la tabla: claves únicas, cifras positivas con fuente, fecha, unidad y evidencia, una sola captura
    por página, el cambio explícito y una vigencia de cotización de como mucho un día. Devuelve '' si la forma
    vale y, si no, lo primero que falla (va en el error del import, `_current_or_stop`)."""
    if not isinstance(prices, tuple) or not prices:
        return 'los precios tienen que ser una tupla no vacía'
    wrong = [str(getattr(item, 'key', item)) for item in prices if not _price_ok(item)]
    if wrong:
        return 'precios sin cifra, unidad, fuente, fecha o huella de evidencia válidas: ' + ', '.join(wrong)
    keys = [item.key for item in prices]
    if len(set(keys)) != len(keys):
        return 'hay claves de precio repetidas'
    pages = {}
    for item in prices:
        pages.setdefault(item.source, set()).add(item.evidence_sha256)
    several = sorted(source for source, values in pages.items() if len(values) > 1)
    if several:
        return 'más de una captura para la misma página: ' + ', '.join(several)
    if not (isinstance(craft, TableAttestation) and _text(craft.key) and _text(craft.statement)
            and _day(craft.observed_at) and isinstance(craft.evidence_sha256, str)
            and _HASH.fullmatch(craft.evidence_sha256) is not None):
        return 'la atestación de Craft no es válida'
    if not (isinstance(exchange, TableExchange) and _amount(exchange.eur_per_usd)
            and _text(exchange.source) and _text(exchange.evidence) and _day(exchange.observed_at)):
        return 'el cambio a euros no es válido'
    if not (isinstance(quote_ttl, timedelta) and timedelta(0) < quote_ttl <= timedelta(days=1)):
        return 'QUOTE_TTL tiene que ser de más de 0 y de como mucho un día'
    return ''


def _payload(prices, craft, exchange, quote_ttl) -> dict:
    return {
        'schemaVersion': SCHEMA_VERSION,
        'prices': [{'key': item.key, 'usd': str(item.usd), 'unit': item.unit, 'source': item.source,
                    'observedAt': item.observed_at, 'evidence': item.evidence,
                    'evidenceSha256': item.evidence_sha256}
                   for item in sorted(prices, key=lambda value: value.key)],
        'craft': {'key': craft.key, 'statement': craft.statement, 'observedAt': craft.observed_at,
                  'evidenceSha256': craft.evidence_sha256},
        'exchange': {'eurPerUsd': str(exchange.eur_per_usd), 'rounding': 'ceiling_cent',
                     'source': exchange.source, 'observedAt': exchange.observed_at,
                     'evidence': exchange.evidence},
        'quoteTtlSeconds': int(quote_ttl.total_seconds()),
    }


def build_price_table(prices, craft, exchange, quote_ttl) -> PriceTable:
    """Monta una versión de la tabla con su huella. Es pura y no lanza: si la forma no es válida, `valid=False` y
    huella vacía, y los validadores la rechazan (fallo cerrado, «sin precio»). La versión vigente no llega a ese
    caso: la monta `_current_or_stop`, que para el import."""
    valid = not _integrity_problem(prices, craft, exchange, quote_ttl)
    digest = ''
    if valid:
        canonical = json.dumps(_payload(prices, craft, exchange, quote_ttl), ensure_ascii=False,
                               sort_keys=True, separators=(',', ':'), allow_nan=False)
        digest = sha256(canonical.encode()).hexdigest()
    return PriceTable(prices if isinstance(prices, tuple) else (), craft, exchange, quote_ttl,
                      digest, valid)


def _current_or_stop(prices, craft, exchange, quote_ttl) -> PriceTable:
    """La versión vigente, montada al importar. Si no valida, RuntimeError con lo que falla: el import se para, y
    con él el arranque de la API y de los workers, y las entradas de ci/pruebas_imagen.sh, que importan app.main.
    Sin esto, una fecha mal escrita, una huella de 63 caracteres o dos capturas de la misma página pasaban la CI
    y en DEV dejaban sin precio cada cotización (400 quote_failed) sin ningún log (hallazgo M1)."""
    problem = _integrity_problem(prices, craft, exchange, quote_ttl)
    if problem:
        raise RuntimeError(f'La tabla de precios en código (creative_price_table) no es válida: {problem}.')
    return build_price_table(prices, craft, exchange, quote_ttl)


_CURRENT = _current_or_stop(PRICES, CRAFT_CLIP, EUR_PER_USD, QUOTE_TTL)


def current_price_table() -> PriceTable:
    """La versión vigente: la de este commit."""
    return _CURRENT


def price_table_sha256() -> str:
    return _CURRENT.sha256


def table_is_current(value) -> bool:
    """¿`value` es la huella de la tabla vigente (y la tabla es válida)?"""
    table = _CURRENT
    return table.valid and isinstance(value, str) and value == table.sha256


def quote_window_ok(checked_at, expires_at, now) -> bool:
    """Una cotización vale desde que se calcula (`checked_at`) hasta `expires_at`, y esa ventana no pasa de la
    vigencia de la tabla (QUOTE_TTL). Fechas con zona horaria; fuera de la ventana, rechazo."""
    if not _CURRENT.valid or not all(isinstance(value, datetime) and value.utcoffset() is not None
                                     for value in (checked_at, expires_at, now)):
        return False
    return checked_at <= now < expires_at <= checked_at + _CURRENT.quote_ttl


def veo_audio_720p_usd_per_second() -> dict[str, Decimal]:
    """Tarifa por segundo de cada Veo de la tabla vigente, por id de modelo. Tabla no válida: vacío."""
    if not _CURRENT.valid:
        return {}
    return {item.key[len(VEO_AUDIO_720P):]: item.usd for item in _CURRENT.prices
            if item.key.startswith(VEO_AUDIO_720P)}


def page_evidence_sha256(source: str) -> str:
    """Huella de la captura de una página de precios de la tabla vigente ('' si no hay filas de esa página)."""
    values = {item.evidence_sha256 for item in _CURRENT.prices if item.source == source}
    return values.pop() if _CURRENT.valid and len(values) == 1 else ''


def usd_to_eur(amount_usd) -> Decimal:
    """Pasa un máximo en USD a € con el cambio explícito de la tabla y redondeo al alza al céntimo."""
    table = _CURRENT
    try:
        value = Decimal(str(amount_usd))
    except InvalidOperation:
        raise ValueError('No hay un cambio a euros vigente para ese importe.') from None
    if not table.valid or not value.is_finite() or value < 0:
        raise ValueError('No hay un cambio a euros vigente para ese importe.')
    return (value * table.exchange.eur_per_usd).quantize(_CENT, rounding=ROUND_CEILING)


def quote_priced_with_current_table(quote_snapshot) -> bool:
    """¿Todas las líneas de coste de una cotización persistida llevan la huella de la tabla vigente?"""
    costs = quote_snapshot.get('costs') if isinstance(quote_snapshot, dict) else None
    return (isinstance(costs, list) and bool(costs)
            and all(isinstance(item, dict) and table_is_current(item.get('priceTableSha256'))
                    for item in costs))


def _per_model(prefix: str) -> dict[str, Decimal]:
    if not _CURRENT.valid:
        return {}
    return {item.key[len(prefix):]: item.usd for item in _CURRENT.prices if item.key.startswith(prefix)}


def image_rates() -> tuple[dict[str, Decimal], dict[str, Decimal], dict[str, Decimal], dict[str, int]]:
    """(entrada $/M, texto de salida $/M, imagen 1K $/imagen, tokens por imagen de entrada) por id de modelo, solo
    para los modelos con las tres cifras en la tabla vigente. Tabla no válida: todo vacío."""
    inputs, texts, images = _per_model(IMAGE_INPUT), _per_model(IMAGE_TEXT_OUTPUT), _per_model(IMAGE_OUTPUT_1K)
    models = set(inputs) & set(texts) & set(images) & set(IMAGE_INPUT_TOKENS_PER_IMAGE)
    return ({m: inputs[m] for m in models}, {m: texts[m] for m in models},
            {m: images[m] for m in models}, {m: IMAGE_INPUT_TOKENS_PER_IMAGE[m] for m in models})


def lyria_clip_usd(model: str) -> Decimal | None:
    return _per_model(LYRIA_CLIP).get(model)


def chirp_hd_usd_per_million_characters() -> Decimal | None:
    item = _CURRENT.price(CHIRP_HD) if _CURRENT.valid else None
    return item.usd if item else None
