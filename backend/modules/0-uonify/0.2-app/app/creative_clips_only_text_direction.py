"""Director «vídeo desde texto» del clip simple (clips-only, motor 090). PURO e INERTE.

Paso 2 del vídeo desde texto (dueño, 28-11-2026): el cliente escribe en el chat de Uony el vídeo que quiere,
sin foto, como en Google Flow. Uony entiende qué se ve, qué pasa, la cámara, el estilo, el sonido y cómo
acaba, y rellena `TextVideoBrief`. Con eso, este módulo compone EN EL SERVIDOR:
  * la instrucción para Veo EN INGLÉS (el idioma de los prompts de Veo: ficha vertex-veo §3.2 y U13), con su
    plantilla y sus límites: personas solo adultas y nunca reales conocidas, sin texto en pantalla, sin marcas
    ajenas y sin testimonios;
  * el resumen EN ESPAÑOL para la tarjeta (`text_video_card_summary`).

D-PROTECCIÓN (regla 1): la instrucción en inglés, la plantilla y los límites no salen del servidor, ni al
navegador ni al modelo. Al navegador solo va el resumen en español, que además se comprueba card-safe (sin
ids ni nombres de modelo, sin hashes, sin gs:// y sin enlaces).

Dos límites se comprueban ya en el brief, y no solo en la plantilla:
  * personas solo adultas (11-12-2026, dueño: se habilitan personas y partes del cuerpo; antes M2 las
    prohibía): un campo en inglés que pide que se vean niños o menores se rechaza antes de cotizar. Si no, la
    tarjeta prometería lo que la instrucción niega, y Veo (personGeneration='allow_adult') lo bloquearía;
  * los textos de la tarjeta se miden como la interfaz, en unidades UTF-16 (M1): si uno no cabe, la
    interfaz descarta la tarjeta entera sin avisar.
Cada fallo dice qué campo falla y por qué, sin su valor (`ClipsOnlyTextDirectionError.fields`), para que
Uony corrija el brief.

Petición: `veo_request` SIN imagen (texto a vídeo), Veo 3.1 Fast, 8 s, 720p, 16:9 y con sonido. Los fija
`veo_request`, igual que personGeneration='allow_adult' (solo adultos). El storageUri lo pone el despacho
(reserva §6), como en el clip de la foto. `strategy_sha256` = hash canónico de ESTA dirección (brief, plano,
instrucción, proporción y duración), igual que el director de la foto: nunca un StrategyBinding sintético.

PURO: sin red, sin BD y sin estado. No cotiza, no autoriza y no gasta. Pendiente del veto de consultor-google
(la petición, la plantilla y el precio) antes de tener llamador vivo.
"""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import json
import re
from typing import Literal
import unicodedata

from pydantic import Field, ValidationError, ValidationInfo, field_validator

from .conversation_forms import ui_length
from .creative_composite_quote import canonical_sha256
from .creative_google_capabilities import ModelId, model_label
from .creative_planning import AUDITED_PROJECT
from .creative_request_fingerprint import fingerprint
from .creative_video_batch import VideoBatch
from .creative_video_contracts import (VERIFIED_VIDEO_ASPECTS,
                                        VERIFIED_VIDEO_DURATIONS,
                                        VERIFIED_VIDEO_RESOLUTION, VideoRequest,
                                        veo_request)
from .creative_video_direction import DirectedVideoBatch, ShotDirection
from .onboarding import StrictBody

# Motor del catálogo como STRING (`.value`), igual que el director de la foto: `veo_request` interpola el modelo
# en el endpoint y un miembro Enum se formatearía como su repr en Python 3.12+.
_TEXT_MODEL = ModelId.VEO_31_FAST.value
# 720p fijo; la duración del plano la elige el cliente entre las del modelo (4, 6 u 8 s, 12-12), 8 por defecto.
TEXT_VIDEO_DURATION_SECONDS = 8
TEXT_VIDEO_DURATIONS = (4, 6, 8)
TEXT_VIDEO_RESOLUTION = VERIFIED_VIDEO_RESOLUTION
_SHOT_UNIT = 'shot-01'

# --- Plantilla de la instrucción para Veo (inglés, SOLO servidor). Cambiarla cambia la identidad del director.
_OPENING = 'A single continuous {seconds}-second shot with no cuts or transitions.'
_CAMERA_PHRASES = {
    'hold': 'static, locked-off camera; the frame stays still',
    'follow': 'the camera smoothly tracks the main subject and keeps it in frame',
    'reveal': 'a slow, steady camera move that gradually reveals the scene',
    'motivated_move': 'the camera moves only when the action motivates it, smoothly and steadily',
}
_AUDIO_RULE = 'No speech, voice-over, dialogue, singing or lyrics.'
_LIMITS = (
    'Any person shown is an adult; no children or minors, and no real, famous or identifiable people.',
    'No on-screen text, captions, subtitles, titles, numbers, logos or watermarks.',
    'Do not show, imitate or name any real brand, trademark, branded packaging or copyrighted character.',
    'No testimonials, reviews, endorsements, ratings, prices, discounts or claims about results.',
    'Do not invent proof, evidence or interface states.',
    'Preserve physical cause, contact and consequence.',
)
# Propósito fijo del plano (registro de la dirección; la instrucción usa los campos del brief).
_PURPOSE = 'Self-contained {seconds}-second text-to-video clip that shows the client brief.'

# Identidad del director (F4 del director de la foto): versión + plantilla. Si cambia una sola frase de la
# plantilla, cambia `skill_source_sha256`, que la cotización persiste en su snapshot de ejecución.
_DIRECTOR = 'clips_only_text_director'
_DIRECTOR_VERSION = 'clips-only-text/3'
_DIRECTOR_SOURCE_SHA256 = canonical_sha256({
    'director': _DIRECTOR, 'version': _DIRECTOR_VERSION, 'schemaVersion': 1,
    'model': _TEXT_MODEL, 'durationSeconds': list(TEXT_VIDEO_DURATIONS),
    'resolution': TEXT_VIDEO_RESOLUTION, 'opening': _OPENING,
    'cameraPhrases': _CAMERA_PHRASES, 'audioRule': _AUDIO_RULE,
    'limits': list(_LIMITS), 'purpose': _PURPOSE,
})

# --- Comprobaciones de texto. Valen para todos los campos; en los de la tarjeta (español) son D-PROTECCIÓN.
_LINK = re.compile(r'(?:[a-z][a-z0-9+.-]*://|www\.)', re.IGNORECASE)
_SHA256 = re.compile(r'[0-9a-fA-F]{64}')
_RAW_MODEL_IDS = frozenset(item.value.lower() for item in ModelId)
_MODEL_LABELS = frozenset(label.lower() for label in map(model_label, (item.value for item in ModelId))
                          if label)
# Topes de los textos de la tarjeta (M1), en unidades UTF-16 como `text.length` en la interfaz (estudioCard.ts):
# un emoji fuera del plano básico cuenta 2. Si el resumen, que es el título de la escena, pasa de 120, la
# interfaz descarta la tarjeta entera sin avisar. `max_length` de pydantic cuenta puntos de código: no basta.
_CARD_TEXT_MAX = {'titleEs': 80, 'summaryEs': 120}

# --- Personas solo adultas (11-12-2026). Lista CORTA y por palabra entera, en los campos en inglés: corta lo
# evidente («a girl waves…», «children playing»); lo que se escape lo frena la plantilla y personGeneration.
# No cuenta lo que nombra una palabra de la lista sin pedir que se vea un menor: la negación («no children»),
# la categoría de producto («kids' shoes») y las palabras compuestas («baby-blue»).
_MINOR_WORDS = frozenset((
    'boy', 'boys', 'girl', 'girls', 'child', 'children', 'kid', 'kids', 'baby', 'babies', 'toddler',
    'toddlers', 'teen', 'teens', 'teenager', 'teenagers', 'schoolboy', 'schoolgirl', 'infant', 'infants'))
_PRODUCT_CATEGORIES = frozenset(("men's", "women's", "children's", "kids'", "boys'", "girls'", "babies'"))
_NEGATIONS = frozenset(('no', 'not', 'without', 'neither', 'nor'))
_NEGATION_LINKS = frozenset(('a', 'an', 'any', 'single', 'other', 'visible', 'or', ','))  # siguen negando
_WORDS = re.compile(r"[a-z]+(?:[-'][a-z]+)*'?|[,.;:!?]")
_TYPOGRAPHIC = str.maketrans({'\u2018': "'", '\u2019': "'", '\u2010': '-', '\u2011': '-'})
# Motivo por campo que se devuelve al modelo: conjunto cerrado, nunca el valor.
_REASONS = {'missing': 'missing', 'string_too_short': 'too_short', 'string_too_long': 'too_long',
            'extra_forbidden': 'not_allowed'}


class ClipsOnlyTextDirectionError(ValueError):
    """Fail-closed: la dirección del vídeo desde texto no es válida (no se cotiza nada).

    `fields`: {campo: motivo} del brief que falla, sin valores, para que Uony lo corrija. Vacío si el fallo
    no es del brief (por ejemplo, el proyecto)."""

    def __init__(self, message: str, fields: dict[str, str] | None = None) -> None:
        super().__init__(message)
        self.fields = dict(fields or {})


class _BriefRule(ValueError):
    """Una regla propia del brief que falla, con su motivo para el modelo (nunca el valor)."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def _clean_text(value: str) -> str:
    """Normaliza espacios y rechaza lo que no es texto llano del cliente (fail-closed)."""
    text = ' '.join(unicodedata.normalize('NFC', value).split())
    if any(unicodedata.category(char) in ('Cc', 'Cf') for char in text):
        raise ValueError('El texto lleva caracteres de control.')
    lowered = text.lower()
    if (_LINK.search(text) or _SHA256.search(text)
            or any(item in lowered for item in _RAW_MODEL_IDS)
            or any(item in lowered for item in _MODEL_LABELS)):
        raise ValueError('El texto lleva enlaces o datos internos.')
    return text


def _asks_for_minors(text: str) -> bool:
    """True si el texto, en inglés, pide que se vea un niño o un menor (solo se admiten personas adultas)."""
    words = _WORDS.findall(text.lower().translate(_TYPOGRAPHIC))
    negated = False
    for index, word in enumerate(words):
        if word in _NEGATIONS:
            negated = True
            continue
        base = word[:-2] if word.endswith("'s") else word.rstrip("'")   # «a woman's hand»: sí es una persona
        person = base in _MINOR_WORDS and word not in _PRODUCT_CATEGORIES
        listed = words[index + 1:index + 2] in (['or'], ['nor'])     # «no animals or people»
        if negated and (person or word in _NEGATION_LINKS or listed):
            continue                                       # la negación cubre la lista entera
        negated = False
        if person:
            return True
    return False


class TextVideoBrief(StrictBody):
    """Lo que Uony ha entendido del vídeo que pide el cliente.

    Los campos de la escena (qué se ve, qué pasa, la cámara, el estilo, el sonido y cómo acaba) van EN INGLÉS:
    son para Google y se quedan en el servidor. `titleEs` y `summaryEs` van EN ESPAÑOL: son para la tarjeta.
    Horizontal (16:9) o vertical (9:16); 4, 6 u 8 s (8 por defecto); 720p fijo (sin campo). Sin menores en los campos en inglés, y los textos
    de la tarjeta caben en la interfaz."""
    scene: str = Field(min_length=8, max_length=320)            # qué se ve: sujeto, lugar y encuadre
    action: str = Field(min_length=8, max_length=640)           # qué pasa
    camera: Literal['hold', 'follow', 'reveal', 'motivated_move']  # movimiento de cámara
    cameraDetail: str | None = Field(default=None, min_length=8, max_length=200)  # matiz de cámara
    style: str = Field(min_length=8, max_length=240)            # estilo visual, luz y color
    sound: str = Field(min_length=8, max_length=240)            # sonido ambiente, efectos o música
    ending: str = Field(min_length=8, max_length=420)           # cómo acaba
    # 16:9 o 9:16 (boceto v3, 11-12-2026: «Ajustes de la próxima pieza»); los dos están verificados en Veo.
    aspectRatio: Literal['16:9', '9:16'] = '16:9'
    # 11-12: calidad que elige el cliente (nunca un modelo). alta = Veo 3.1; media y baja = Veo 3.1 Fast.
    quality: Literal['alta', 'media', 'baja'] = 'media'
    # 12-12 (dueño, como Flow): el Veo que el cliente eligió en «Ajustes de la próxima pieza»; lo pone el servidor.
    model: str | None = Field(default=None, max_length=80)
    # 12-12 (dueño): la duración del plano, hasta el máximo del modelo; un vídeo más largo se monta con varios.
    durationSeconds: Literal[4, 6, 8] = TEXT_VIDEO_DURATION_SECONDS
    titleEs: str = Field(min_length=3, max_length=_CARD_TEXT_MAX['titleEs'])      # título corto de la tarjeta
    summaryEs: str = Field(min_length=8, max_length=_CARD_TEXT_MAX['summaryEs'])  # la escena, para la tarjeta

    @field_validator('scene', 'action', 'cameraDetail', 'style', 'sound', 'ending',
                     'titleEs', 'summaryEs', mode='before')
    @classmethod
    def plain_text(cls, value, info: ValidationInfo):
        # Antes de las longitudes: se mide el texto ya normalizado. Lo que no es str lo rechaza el modo estricto.
        if not isinstance(value, str):
            return value
        text = _clean_text(value)
        # Un matiz de cámara vacío equivale a no darlo (los modelos suelen mandar "" en los opcionales).
        return None if info.field_name == 'cameraDetail' and not text else text

    @field_validator('titleEs', 'summaryEs')
    @classmethod
    def fits_the_card(cls, value: str, info: ValidationInfo) -> str:
        # Después de `max_length`, que cuenta puntos de código: aquí se mide como la interfaz (M1).
        if ui_length(value) > _CARD_TEXT_MAX[info.field_name]:
            raise _BriefRule('too_long')
        return value

    @field_validator('scene', 'action', 'cameraDetail', 'style', 'sound', 'ending')
    @classmethod
    def adults_only(cls, value: str | None) -> str | None:
        if value is not None and _asks_for_minors(value):
            raise _BriefRule('minors')
        return value


@dataclass(frozen=True)
class TextVideoCardSummary:
    """Lo único del brief que llega al navegador: el título y el resumen en español."""
    title: str
    summary: str


def _failures(exc: ValidationError) -> dict[str, str]:
    """{campo: motivo} sin valores. Una clave que no es del esquema cuenta como 'brief': no se repite lo que
    mandó el modelo."""
    failures: dict[str, str] = {}
    for error in exc.errors():
        loc = error.get('loc') or ('brief',)
        field = loc[0] if loc[0] in TextVideoBrief.model_fields else 'brief'
        rule = (error.get('ctx') or {}).get('error')
        reason = rule.reason if isinstance(rule, _BriefRule) else _REASONS.get(error['type'], 'invalid')
        failures.setdefault(field, reason)
    return dict(sorted(failures.items())) or {'brief': 'invalid'}


def parse_text_video_brief(brief: TextVideoBrief | dict) -> TextVideoBrief:
    """Valida el brief con el esquema estricto (campos extra, longitudes, texto llano, tarjeta y menores).
    Fail-closed. El error dice qué campos fallan y por qué, sin eco de los valores (puede acabar en un log)."""
    if isinstance(brief, TextVideoBrief):
        return brief
    if not isinstance(brief, dict):
        raise ClipsOnlyTextDirectionError('La dirección del vídeo debe ser un objeto.', {'brief': 'invalid'})
    try:
        return TextVideoBrief.model_validate(brief)
    except ValidationError as exc:
        fields = _failures(exc)
        raise ClipsOnlyTextDirectionError('Dirección de vídeo no válida: ' + ', '.join(fields),
                                          fields) from None


def text_video_card_summary(brief: TextVideoBrief | dict) -> TextVideoCardSummary:
    """El resumen EN ESPAÑOL para la tarjeta (card-safe). Nunca lleva la instrucción en inglés."""
    parsed = parse_text_video_brief(brief)
    return TextVideoCardSummary(parsed.titleEs, parsed.summaryEs)


def _sentence(text: str) -> str:
    return text if text.endswith(('.', '!', '?')) else text + '.'


def _text_shot(brief: TextVideoBrief) -> ShotDirection:
    """El plano único tipado (ShotDirection, esquema estricto): sin voz, sin texto generado y continuo."""
    try:
        return ShotDirection(
            unitId=_SHOT_UNIT, purpose=_PURPOSE.format(seconds=brief.durationSeconds), framing=brief.scene, action=brief.action,
            camera=brief.camera, endState=brief.ending, transition='continuous',
            spokenAudioMode='none', sound=brief.sound, overlayText=[])
    except ValueError:
        raise ClipsOnlyTextDirectionError('Plano de vídeo no válido.') from None  # sin eco de valores


def _text_prompt(direction: ShotDirection, brief: TextVideoBrief) -> str:
    """La instrucción para Veo, en inglés: plantilla + campos del brief + límites. Solo servidor."""
    camera = _CAMERA_PHRASES[direction.camera]
    if brief.cameraDetail:
        camera = f'{camera}; {brief.cameraDetail}'
    return ' '.join((
        _OPENING.format(seconds=brief.durationSeconds),
        f'Scene: {_sentence(direction.framing)}',
        f'Action: {_sentence(direction.action)}',
        f'Camera: {_sentence(camera)}',
        f'Style: {_sentence(brief.style)}',
        f'Ending: {_sentence(direction.endState)}',
        f'Sound: {_sentence(direction.sound)} {_AUDIO_RULE}',
        *_LIMITS))


_TEXT_MODELS = frozenset({ModelId.VEO_31.value, ModelId.VEO_31_FAST.value})


def text_video_model(quality: str = 'media', model: str | None = None) -> str:
    """El Veo elegido por el cliente (12-12, como Flow) si este director lo sabe usar; si no, el de la calidad."""
    from .model_catalog import resolve_quality
    if model and model in _TEXT_MODELS:
        return model
    model = resolve_quality('video', quality, _TEXT_MODELS)
    return model if model in _TEXT_MODELS else _TEXT_MODEL


def _assemble_text_batch(request: VideoRequest, *, project: str, seconds: int) -> VideoBatch:
    """VideoBatch de 1 plano. Misma canonicalización que `prepare_video_batch` (y que el director de la
    foto), para que `batch_sha256` y las huellas cuadren aguas abajo. `prepare_video_batch` no sirve: parte
    el texto en planos de 4 s. El subtotal queda sin fijar: el precio autoritativo es el de la cotización."""
    hashes = (fingerprint(request).sha256,)
    canonical = json.dumps({'project': project, 'model': request.model,
                            'requestedSeconds': seconds,
                            'requestHashes': hashes},
                           sort_keys=True, separators=(',', ':'))
    return VideoBatch(
        project, request.model, seconds, seconds, 0,
        (request,), hashes, sha256(canonical.encode()).hexdigest(), None)


def _direction_strategy_sha256(brief: TextVideoBrief, direction: ShotDirection, prompt: str) -> str:
    """Hash canónico de ESTA dirección (= strategy_sha256). Incluye lo que vio el cliente (español)."""
    return canonical_sha256({
        'schemaVersion': 1,
        'kind': 'clips_only_text_video',
        'directorVersion': _DIRECTOR_VERSION,
        'aspectRatio': brief.aspectRatio,
        'durationSeconds': brief.durationSeconds,
        'brief': brief.model_dump(mode='json'),
        'direction': direction.model_dump(mode='json'),
        'prompt': prompt,
    })


def compile_clips_only_text_batch(brief: TextVideoBrief | dict, *, project: str) -> DirectedVideoBatch:
    """Dirección «vídeo desde texto»: 1 plano text_to_video (Veo 3.1 Fast, 8 s, 720p, 16:9, con sonido).

    `brief`: lo que Uony entendió (esquema `TextVideoBrief`). `project` == AUDITED_PROJECT (el plan ancla).
    Devuelve un `DirectedVideoBatch` de 1 plano, sin voz, con `strategy_sha256` = hash de esta dirección y
    `execution_authorized=False`. La petición no lleva storageUri (lo pone el despacho) ni entradas."""
    parsed = parse_text_video_brief(brief)
    if project != AUDITED_PROJECT:
        raise ClipsOnlyTextDirectionError('El proyecto Google no coincide con la capacidad auditada.')
    if (parsed.aspectRatio not in VERIFIED_VIDEO_ASPECTS
            or parsed.durationSeconds not in VERIFIED_VIDEO_DURATIONS):  # invariantes de config
        raise ClipsOnlyTextDirectionError('Proporción o duración de vídeo no verificadas.')
    direction = _text_shot(parsed)
    prompt = _text_prompt(direction, parsed)
    try:
        request = veo_request(project, (text_video_model(parsed.quality, parsed.model) if parsed.model else text_video_model(parsed.quality)), prompt, None, output_uri=None,
                              aspect_ratio=parsed.aspectRatio,
                              duration_seconds=parsed.durationSeconds)
    except ValueError as exc:
        raise ClipsOnlyTextDirectionError('La petición de vídeo no es válida.') from exc
    if request.mode != 'text_to_video' or request.input_manifest:  # invariante: sin foto ni entradas
        raise ClipsOnlyTextDirectionError('El vídeo desde texto no admite entradas.')
    batch = _assemble_text_batch(request, project=project, seconds=parsed.durationSeconds)
    strategy_sha256 = _direction_strategy_sha256(parsed, direction, prompt)
    return DirectedVideoBatch(
        _DIRECTOR_VERSION, _DIRECTOR_SOURCE_SHA256, (direction,), batch,
        (), strategy_sha256, False)
