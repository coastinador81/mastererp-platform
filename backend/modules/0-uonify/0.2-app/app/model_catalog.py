"""Catálogo vivo de modelos de Google: el código pide una FUNCIÓN (alias), nunca un id fijo.

Decisión del dueño (10-12-2026): cuando Google saca un modelo nuevo o retira uno, Uonify lo
incorpora solo, sin que nadie edite el código. Este módulo es la única puerta:

- ``resolve_model(alias)`` devuelve el id que hay que llamar HOY para esa función.
- ``allowed_models(alias)`` devuelve los ids aceptables para esa función (base + vivos).
- ``canonical_model(model)`` devuelve el id BASE de su familia (el que conocen los contratos,
  precios y pruebas), para que un sucesor de la misma familia reutilice ese contrato.

La BASE de abajo es la de siempre y nunca desaparece: si el estado vivo falta, está corrupto o
apunta a algo no probado, se usa la base. El estado vivo lo escribe el vigilante
(``model_watch.py``) tras descubrir el modelo en Google y pasar su prueba de humo.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
import contextvars
import json
import logging
import os
import re
import threading
import time

from . import model_naming as naming

logger = logging.getLogger(__name__)

STATE_KEY = 'uonify:model-catalog:v1'
STATE_SCHEMA = 1
CACHE_SECONDS = 60.0
# Días antes de la retirada en los que una función deja de usar un modelo.
RETIRE_MARGIN_DAYS = 30
MAX_STATE_BYTES = 256 * 1024


@dataclass(frozen=True)
class Family:
    """Una familia es un patrón de ids que comparten forma de llamada y contrato."""
    name: str
    pattern: re.Pattern
    modality: str  # text, live, transcribe, video, image, speech, music

    def version(self, model: str):
        """Tupla comparable de la versión del id, o None si no es de esta familia."""
        match = self.pattern.fullmatch(model)
        if not match:
            return None
        parts = []
        for index, group in enumerate(match.groups()):
            numbers = [int(piece) for piece in re.findall(r'\d+', group or '')]
            if index == 0:
                numbers = (numbers + [0, 0])[:2]  # «3» == «3.0»: mayor y menor siempre.
            parts.extend(numbers)
        # Un id «-preview» va por detrás del estable de la misma versión.
        return (*parts, 0 if model.endswith('-preview') else 1)


def _family(name, pattern, modality):
    return Family(name, re.compile(pattern), modality)


FAMILIES = {family.name: family for family in (
    _family('gemini-flash', r'gemini-(\d+(?:\.\d+)?)-flash(-preview)?', 'text'),
    _family('gemini-flash-lite', r'gemini-(\d+(?:\.\d+)?)-flash-lite(-preview)?', 'text'),
    _family('gemini-pro', r'gemini-(\d+(?:\.\d+)?)-pro(-preview)?', 'text'),
    _family('gemini-live', r'gemini-(\d+(?:\.\d+)?)-live', 'live'),
    _family('gemini-transcribe-live', r'gemini-(\d+(?:\.\d+)?)-transcribe-live', 'transcribe'),
    _family('veo-fast', r'veo-(\d+(?:\.\d+)?)-fast-generate-(\d{3})', 'video'),
    _family('veo', r'veo-(\d+(?:\.\d+)?)-generate-(\d{3})', 'video'),
    _family('omni-flash', r'gemini-omni-(\d+(?:\.\d+)?)-flash(-preview)?', 'video'),
    _family('nano-banana', r'gemini-nano-banana-(\d+(?:\.\d+)?)', 'image'),
    _family('flash-image', r'gemini-(\d+(?:\.\d+)?)-flash-image', 'image'),
    _family('pro-image', r'gemini-(\d+(?:\.\d+)?)-pro-image', 'image'),
    _family('gemini-tts', r'gemini-(\d+(?:\.\d+)?)-flash-tts', 'speech'),
    _family('lyria-clip', r'lyria-(\d+(?:\.\d+)?)-clip(-preview)?', 'music'),
)}


@dataclass(frozen=True)
class Alias:
    """Una función de Uonify. ``ga_only``: solo modelos en GA (uso comercial)."""
    name: str
    family: str
    base: str
    ga_only: bool
    label: str


ALIASES = {alias.name: alias for alias in (
    # Uony
    Alias('chat.agente', 'gemini-flash', 'gemini-3.5-flash', True, 'Chat de Uony'),
    Alias('chat.ligero', 'gemini-flash-lite', 'gemini-3.5-flash-lite', True,
          'Tareas sencillas y clasificación'),
    Alias('chat.razonamiento', 'gemini-pro', 'gemini-3.1-pro-preview', False,
          'Análisis complejo'),
    Alias('voz.vivo', 'gemini-live', 'gemini-3.8-live', True, 'Voz en directo de Uony'),
    Alias('voz.transcripcion', 'gemini-transcribe-live', 'gemini-3.5-transcribe-live', False,
          'Transcripción en directo'),
    # Estudio
    Alias('video.rapido', 'veo-fast', 'veo-3.1-fast-generate-001', True, 'Vídeo rápido'),
    Alias('video.calidad', 'veo', 'veo-3.1-generate-001', True, 'Vídeo de calidad'),
    Alias('video.omni', 'omni-flash', 'gemini-omni-1.1-flash-preview', False,
          'Vídeo con referencias y edición'),
    Alias('imagen.rapida', 'nano-banana', 'gemini-nano-banana-2.1', True, 'Imagen rápida'),
    Alias('imagen.estandar', 'flash-image', 'gemini-3.1-flash-image', True, 'Imagen'),
    Alias('imagen.calidad', 'pro-image', 'gemini-3-pro-image', True, 'Imagen de calidad'),
    Alias('voz.narracion', 'gemini-tts', 'gemini-2.5-flash-tts', False, 'Voz en off'),
    Alias('musica.clip', 'lyria-clip', 'lyria-3-clip-preview', False, 'Música'),
)}
# Funciones que pasan SOLAS al modelo más nuevo que haya superado la prueba de humo. Las del
# Estudio cambian solo cuando su modelo se retira o desaparece, porque su precio y su contrato
# (cotización, duración, formatos) están fijados al modelo base: un sucesor se prueba y queda
# listo, pero no se usa hasta que haga falta (o hasta que el precio vivo exista).
NEWEST_ALIASES = frozenset({'chat.agente', 'chat.ligero', 'chat.razonamiento', 'voz.vivo',
                            'voz.transcripcion'})
# Chirp 3 HD (Cloud Text-to-Speech) no es un modelo de Vertex: no se versiona por id y queda fijo.
FIXED_MODELS = frozenset({'chirp-3-hd'})


def family_of(model: str):
    """La familia de un id, eligiendo la coincidencia más específica (flash-lite antes que flash)."""
    if not isinstance(model, str):
        return None
    for name in ('gemini-flash-lite', 'gemini-transcribe-live', 'flash-image', 'pro-image',
                 'gemini-tts', 'veo-fast', 'omni-flash'):
        if FAMILIES[name].version(model) is not None:
            return FAMILIES[name]
    for family in FAMILIES.values():
        if family.version(model) is not None:
            return family
    return None


# --------------------------------------------------------------------------- estado vivo

class _Store:
    """Lee el estado vivo de Redis con caché en proceso; sin Redis, todo es la base."""

    def __init__(self):
        self._lock = threading.Lock()
        self._client = None
        self._client_ready = False
        self._state = None
        self._read_at = 0.0

    def _redis(self):
        if not self._client_ready:
            self._client_ready = True
            url = os.environ.get('UONIFY_SESSION_REDIS_URL', '').strip()
            if url:
                try:
                    from redis import Redis
                    self._client = Redis.from_url(url, socket_connect_timeout=0.2,
                                                  socket_timeout=0.2, decode_responses=True)
                except Exception as error:  # pragma: no cover - import/config
                    logger.warning('model_catalog_redis_unavailable error_class=%s',
                                   type(error).__name__)
        return self._client

    def state(self):
        now = time.monotonic()
        with self._lock:
            if self._state is not None and now - self._read_at < CACHE_SECONDS:
                return self._state
            raw, unavailable = None, ()
            client = self._redis()
            if client is not None:
                try:
                    raw = client.get(STATE_KEY)
                    unavailable = tuple(client.hkeys(UNAVAILABLE_KEY) or ())
                except Exception as error:
                    logger.warning('model_catalog_read_failed error_class=%s',
                                   type(error).__name__)
            self._state = parse_state(raw) or {}
            if unavailable:
                self._state = {**self._state, '_unavailable': frozenset(unavailable)}
            self._read_at = now
            return self._state

    def write(self, state: dict):
        client = self._redis()
        if client is None:
            raise RuntimeError('model_catalog_store_unavailable')
        raw = json.dumps(state, sort_keys=True, separators=(',', ':'))
        if len(raw.encode()) > MAX_STATE_BYTES:
            raise ValueError('model_catalog_state_too_large')
        client.set(STATE_KEY, raw)
        with self._lock:
            self._state = parse_state(raw) or {}
            self._read_at = time.monotonic()

    def forget(self):
        with self._lock:
            self._read_at = 0.0

    def override(self, state):
        """Solo pruebas: fija el estado sin Redis."""
        with self._lock:
            self._client_ready = True
            self._state = state or {}
            self._read_at = float('inf') if state is not None else 0.0


STORE = _Store()


def parse_state(raw):
    """Estado vivo validado, o None. Nada de lo que no encaje pasa."""
    if not isinstance(raw, str) or len(raw.encode()) > MAX_STATE_BYTES:
        return None
    try:
        data = json.loads(raw)
    except ValueError:
        return None
    if not isinstance(data, dict) or data.get('schema') != STATE_SCHEMA:
        return None
    models = data.get('models')
    aliases = data.get('aliases')
    if not isinstance(models, dict) or not isinstance(aliases, dict):
        return None
    return data


def _today():
    return date.today()


def _retire_soon(info: dict, today: date) -> bool:
    retire_on = info.get('retire_on')
    if not retire_on:
        return False
    try:
        when = date.fromisoformat(retire_on)
    except (TypeError, ValueError):
        return False
    return (when - today).days <= RETIRE_MARGIN_DAYS


UNAVAILABLE_KEY = 'uonify:model-catalog:unavailable'
UNAVAILABLE_SECONDS = 24 * 60 * 60


def report_unavailable(model: str) -> None:
    """Google dijo que un modelo VIVO no existe (404): deja de usarse ya, sin esperar al
    vigilante. Los ids base nunca se marcan (no hay a dónde volver)."""
    if (not isinstance(model, str) or model in _BASE_TO_ALIAS
            or (family_of(model) is None and naming.capability_of(model) is None)):
        return
    client = STORE._redis()
    if client is None:
        return
    try:
        client.hset(UNAVAILABLE_KEY, model, str(int(time.time())))
        client.expire(UNAVAILABLE_KEY, UNAVAILABLE_SECONDS)
        logger.warning('model_catalog_unavailable model=%s', model)
    except Exception as error:
        logger.warning('model_catalog_unavailable_write_failed error_class=%s',
                       type(error).__name__)
    STORE.forget()


def usable(model: str, alias: Alias, state: dict, today: date | None = None) -> bool:
    """Un id vivo es usable para una función si es de su familia, pasó la prueba de humo,
    Google lo lista, no se retira en los próximos 30 días y cumple GA cuando hace falta."""
    today = today or _today()
    family = family_of(model)
    if family is None or family.name != alias.family:
        return False
    info = (state.get('models') or {}).get(model)
    if not isinstance(info, dict):
        return False
    if info.get('smoke') != 'passed' or info.get('missing_since'):
        return False
    if model in (state.get('_unavailable') or ()):
        return False
    if alias.ga_only and info.get('launch_stage') != 'ga':
        return False
    return not _retire_soon(info, today)


def resolve_model(alias_name: str) -> str:
    """El id que hay que llamar hoy para una función. Nunca lanza por el estado vivo."""
    state = STORE.state()
    if alias_name in QUALITY_OF_ALIAS and ((state.get('tiers') or {}).get(
            QUALITY_OF_ALIAS[alias_name][0]) or {}).get('priced'):
        return resolve_quality(*QUALITY_OF_ALIAS[alias_name])
    return _alias_model(alias_name, state)


def _alias_model(alias_name: str, state: dict) -> str:
    alias = ALIASES[alias_name]
    chosen = (state.get('aliases') or {}).get(alias_name)
    if isinstance(chosen, str) and usable(chosen, alias, state):
        return chosen
    return alias.base


def allowed_models(alias_name: str) -> frozenset:
    """Ids aceptables para una función: la base y los vivos usables."""
    alias = ALIASES[alias_name]
    state = STORE.state()
    live = {model for model in (state.get('models') or {}) if usable(model, alias, state)}
    return frozenset({alias.base, *live})


# --------------------------------------------------------------------------- calidades

# Las tres opciones de Uony son ahora calidades del chat (el cliente nunca elige modelo).
QUALITY_OF_ALIAS = {'chat.razonamiento': ('chat', 'alta'), 'chat.agente': ('chat', 'media'),
                    'chat.ligero': ('chat', 'baja')}
_ALIAS_OF_QUALITY = {quality: alias for alias, quality in QUALITY_OF_ALIAS.items()}


def tier_usable(model: str, capability: str, state: dict, today: date | None = None) -> bool:
    """Un id puede servir una calidad si es de esa capacidad, pasó la prueba de humo (o es
    base), Google lo lista, no se ha caído y no se retira en 30 días."""
    if naming.capability_of(model) != capability:
        return False
    info = (state.get('models') or {}).get(model)
    if not isinstance(info, dict) or info.get('missing_since'):
        return False
    if info.get('smoke') not in ('passed', 'base') or model in (state.get('_unavailable') or ()):
        return False
    return not _retire_soon(info, today or _today())


def resolve_quality(capability: str, quality: str, supported=None) -> str:
    """El id para una capacidad y calidad (alta, media o baja). ``supported``: los ids que el
    contrato del llamador sabe usar; si el elegido no está, el más cercano en precio que sí
    esté, y si ninguno, la base. Nunca lanza por el estado vivo."""
    bases = naming.QUALITY_BASES[capability]
    base = bases[quality]
    allowed = None if supported is None else frozenset(supported)
    state = STORE.state()
    tiers = (state.get('tiers') or {}).get(capability) or {}
    order = [model for model in (tiers.get('order') or ()) if isinstance(model, str)]

    def ok(model):
        return (isinstance(model, str) and (allowed is None or model in allowed)
                and (model == base or tier_usable(model, capability, state)))

    if not tiers.get('priced'):
        # Sin precios de Google no hay orden fiable: la función de siempre decide.
        alias_name = _ALIAS_OF_QUALITY.get((capability, quality))
        if alias_name and allowed is None:
            return _alias_model(alias_name, state)
        tiers = {}
    chosen = tiers.get(quality)
    if ok(chosen):
        return chosen
    if chosen in order:
        index = order.index(chosen)
        near = sorted((model for model in order if ok(model)),
                      key=lambda model: (abs(order.index(model) - index), order.index(model)))
        if near:
            return near[0]
    if allowed is None or base in allowed:
        return base
    for other in ('media', 'alta', 'baja'):
        if bases[other] in allowed:
            return bases[other]
    return sorted(allowed)[0] if allowed else base


def catalog_options(capability: str) -> list:
    """Modelos que el cliente puede elegir en «Avanzado» para una capacidad, del más avanzado al
    menos: solo los probados y vigentes de las calidades de hoy, con nombre comercial, precio de
    referencia de Google (USD) y la calidad que ocupan, si alguna. Se rellena solo cada día."""
    state = STORE.state()
    tiers = (state.get('tiers') or {}).get(capability) or {}
    if not tiers.get('priced'):
        return []
    prices = state.get('prices') or {}
    occupied = {}
    for quality in naming.QUALITIES:
        occupied.setdefault(tiers.get(quality), quality)
    return [{'id': model, 'name': naming.display_name(model), 'price': prices.get(model),
             'quality': occupied.get(model)}
            for model in tiers.get('order') or () if isinstance(model, str)
            and tier_usable(model, capability, state)]


# Elección «Avanzado» del chat para la petición en curso: sustituye a la calidad media (el hueco
# con el que se comprueba y registra la petición) solo mientras dure esa petición.
CHAT_CHOICE_SLOT = 'gemini-3.5-flash'
_CHAT_CHOICE = contextvars.ContextVar('uonify_chat_choice', default=None)


def set_chat_choice(model) -> None:
    """Fija (o borra, con None o un id que no está en el catálogo) la elección avanzada."""
    allowed = {option['id'] for option in catalog_options('chat')} if model else set()
    _CHAT_CHOICE.set(model if model in allowed else None)


def quality_snapshot() -> dict:
    """Qué modelo sirve hoy cada calidad de cada capacidad (vista interna, sin secretos)."""
    return {capability: {quality: resolve_quality(capability, quality)
                         for quality in naming.QUALITIES}
            for capability in naming.QUALITY_BASES}


_BASE_TO_ALIAS = {alias.base: alias.name for alias in ALIASES.values()}


def live_id(model: str) -> str:
    """El id que se manda a Google para un id BASE (el que guardan BD, comprobaciones y
    listas blancas). Un id que no es base de ninguna función se devuelve igual."""
    choice = _CHAT_CHOICE.get()
    if choice and model == CHAT_CHOICE_SLOT:
        return choice
    alias_name = _BASE_TO_ALIAS.get(model) if isinstance(model, str) else None
    return resolve_model(alias_name) if alias_name else model


def canonical_model(model: str) -> str:
    """El id BASE de la familia de ``model`` (contrato, precio y pruebas conocidos)."""
    family = family_of(model)
    if family is None:
        return model
    for alias in ALIASES.values():
        if alias.family == family.name:
            return alias.base
    return model


def alias_for_model(model: str):
    """La función cuya familia es la de ``model``, o None."""
    family = family_of(model)
    if family is None:
        return None
    for alias in ALIASES.values():
        if alias.family == family.name:
            return alias.name
    return None


def snapshot() -> dict:
    """Vista legible (sin secretos) del catálogo: qué usa hoy cada función."""
    state = STORE.state()
    return {
        'updatedAt': state.get('updated_at'),
        'aliases': {name: {'label': alias.label, 'model': resolve_model(name),
                           'base': alias.base} for name, alias in ALIASES.items()},
        'qualities': quality_snapshot(),
    }
