"""Imagen desde texto del Estudio (Nano Banana), sobre el motor 090 del clip. Director y cotización.

Paso 1 del plan «Activar vídeo, imagen, voz y música en Estudio» (dueña, 10-12-2026): el cliente le pide a Uony
en el chat escrito una imagen (por ejemplo, la foto de su producto en un escenario) y Uony rellena
`TextImageBrief`. Con eso, este módulo compone EN EL SERVIDOR:
  * la instrucción para el modelo de imagen EN INGLÉS, con su plantilla y sus límites (sin marcas ajenas, sin
    personas famosas ni menores, sin testimonios ni precios inventados; 11-12-2026: personas adultas sí);
  * la tarjeta «Para crear» en español (título, la imagen en una frase, el formato y el máximo en €).

Es la misma cadena que el vídeo desde texto (creative_clips_only_text_quote): hilo Estudio dedicado → lista
piloto → plan DRAFT (ensure) → dirección → draft → operación `image_generation` → binding → techos de la tabla de
precios en código → cotización persistida con el gate §H en la misma transacción. Cambia lo que se genera: una
`ImageRequest` síncrona (1 imagen a 1K) en lugar de un clip de Veo. La autorización, la confirmación
client_explicit del cliente, el despacho del worker y la entrega son las del clip.

D-PROTECCIÓN (regla 1): la instrucción en inglés no sale del servidor. Al navegador solo va la tarjeta: título y
resumen en español (comprobados card-safe), proporción, «1K», el máximo en € y el quoteId.

El modelo se pide por alias (`imagen.rapida`, model_catalog): hoy Nano Banana 2.1, el único con precio en la tabla.
PURO salvo `quote_estudio_text_image`, que escribe en la transacción del llamador. No autoriza ni gasta.
"""
from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import Field, ValidationError, ValidationInfo, field_validator

from .conversation_forms import ui_length
from .creative_clips_only_text_direction import _clean_text
from .creative_composite_quote import canonical_sha256
from .creative_estudio_media import (DirectedEstudioMedia, EstudioMediaError, EstudioMediaQuoteError,
                                     directed_media, quote_estudio_media)
from .creative_image_contracts import VERIFIED_IMAGE_SIZE, image_request
from .creative_image_references import image_reference_request
from .creative_media_limits import image_limits
from .creative_planning import AUDITED_PROJECT
from .creative_image_contracts import IMAGE_MODELS
from .creative_price_table import image_rates
from .model_catalog import resolve_quality
from .model_naming import display_name
from .onboarding import StrictBody

IMAGE_ALIAS = 'imagen.rapida'
_ASPECT_WORDS = {'1:1': 'square 1:1', '4:5': 'vertical 4:5', '3:4': 'vertical 3:4', '4:3': 'horizontal 4:3',
                 '16:9': 'wide horizontal 16:9', '9:16': 'tall vertical 9:16'}

# --- Plantilla de la instrucción (inglés, SOLO servidor). Cambiarla cambia la identidad del director.
_OPENING = 'Create one photorealistic, high-quality image.'
_LIMITS = (
    'Do not add any brand, logo, trademark or label that is not described.',
    'Any person shown is an adult; no children or minors.',
    'Do not depict famous people or public figures; a real person appears only through the reference images.',
    'No testimonials, reviews, ratings, prices, discounts or claims about results.',
    'Do not invent product features, certifications or interface states.',
    'Keep plausible physics: support, contact shadows, reflections and scale.',
)
_DIRECTOR = 'estudio_text_image_director'
_DIRECTOR_VERSION = 'estudio-text-image/2'
_DIRECTOR_SOURCE_SHA256 = canonical_sha256({
    'director': _DIRECTOR, 'version': _DIRECTOR_VERSION, 'schemaVersion': 1, 'alias': IMAGE_ALIAS,
    'imageSize': VERIFIED_IMAGE_SIZE, 'opening': _OPENING, 'limits': list(_LIMITS),
    'aspects': _ASPECT_WORDS,
})
_CARD_TEXT_MAX = {'titleEs': 80, 'summaryEs': 120}
_REASONS = {'missing': 'missing', 'string_too_short': 'too_short', 'string_too_long': 'too_long',
            'extra_forbidden': 'not_allowed', 'literal_error': 'invalid'}


class EstudioImageError(EstudioMediaError):
    """Fail-closed: la dirección de la imagen no es válida (no se cotiza nada)."""


class _BriefRule(ValueError):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


_SCENE_MAX = {'subject': 400, 'setting': 400, 'composition': 300, 'lighting': 300, 'style': 300}


class TextImageBrief(StrictBody):
    """Lo que Uony entiende de la imagen que pide el cliente. Los campos de la escena van EN INGLÉS (para el
    modelo de imagen, se quedan en el servidor); `titleEs` y `summaryEs`, EN ESPAÑOL (para la tarjeta)."""
    subject: str = Field(min_length=8, max_length=400)          # qué se ve: el producto o sujeto principal
    setting: str = Field(min_length=8, max_length=400)          # dónde: fondo, superficie, lugar
    composition: str = Field(min_length=8, max_length=300)      # encuadre y punto de vista
    lighting: str = Field(min_length=8, max_length=300)         # luz
    style: str = Field(min_length=8, max_length=300)            # estilo, color y acabado
    aspectRatio: Literal['1:1', '4:5', '3:4', '4:3', '16:9', '9:16'] = '1:1'
    # 11-12: la calidad que elige el cliente (nunca un modelo); Uonify asigna el modelo (model_catalog).
    quality: Literal['alta', 'media', 'baja'] = 'media'
    # 12-12 (dueño, como Flow): el modelo que el cliente eligió en «Ajustes de la próxima pieza». Lo pone el
    # servidor (apply_next_piece), nunca el modelo de lenguaje: no está en la declaración de la herramienta.
    model: str | None = Field(default=None, max_length=80)
    # 11-12 («como en Flow»): números de las fotos del cliente (list_estudio_photos) que hacen de referencia.
    referencePhotos: list[int] = Field(default_factory=list, max_length=14)
    # 11-12 (dueño): Elementos del Estudio citados con @ (personaje, producto u objeto, lugar); sus fotos son la referencia.
    elements: list[str] = Field(default_factory=list, max_length=6)
    titleEs: str = Field(min_length=3, max_length=_CARD_TEXT_MAX['titleEs'])
    summaryEs: str = Field(min_length=8, max_length=_CARD_TEXT_MAX['summaryEs'])

    @field_validator('subject', 'setting', 'composition', 'lighting', 'style', 'titleEs', 'summaryEs',
                     mode='before')
    @classmethod
    def plain_text(cls, value, info):
        if not isinstance(value, str):
            return value
        text = _clean_text(value)
        # 12-12: una escena larga (p. ej. «con esa misma descripción») se acorta por palabras en vez de rechazar el
        # brief: el rechazo obligaba a Uony a repetir la llamada y el turno se quedaba sin respuesta. Solo los campos
        # de la escena (en inglés, para el modelo); los de la tarjeta siguen con su tope estricto.
        limit = _SCENE_MAX.get(info.field_name)
        if limit and len(text) > limit:
            cut = text[:limit]
            text = (cut.rsplit(' ', 1)[0] if ' ' in cut else cut).rstrip(' ,;:')
        return text

    @field_validator('elements')
    @classmethod
    def element_handles(cls, value: list[str]) -> list[str]:
        cleaned = [str(item).strip() for item in value]
        if any(not 1 <= len(item) <= 121 or not item.isprintable() for item in cleaned):
            raise _BriefRule('invalid')
        return cleaned

    @field_validator('referencePhotos')
    @classmethod
    def distinct_photo_numbers(cls, value: list[int]) -> list[int]:
        if any(not 1 <= number <= 14 for number in value) or len(set(value)) != len(value):
            raise _BriefRule('invalid')
        return value

    @field_validator('titleEs', 'summaryEs')
    @classmethod
    def fits_the_card(cls, value: str, info: ValidationInfo) -> str:
        if ui_length(value) > _CARD_TEXT_MAX[info.field_name]:
            raise _BriefRule('too_long')
        return value


def _failures(exc: ValidationError) -> dict[str, str]:
    failures: dict[str, str] = {}
    for error in exc.errors():
        loc = error.get('loc') or ('brief',)
        field = loc[0] if loc[0] in TextImageBrief.model_fields else 'brief'
        rule = (error.get('ctx') or {}).get('error')
        reason = rule.reason if isinstance(rule, _BriefRule) else _REASONS.get(error['type'], 'invalid')
        failures.setdefault(field, reason)
    return dict(sorted(failures.items())) or {'brief': 'invalid'}


def parse_text_image_brief(brief: TextImageBrief | dict) -> TextImageBrief:
    """Valida el brief (campos extra, longitudes, texto llano y tarjeta). Fail-closed y sin eco de valores."""
    if isinstance(brief, TextImageBrief):
        return brief
    if not isinstance(brief, dict):
        raise EstudioImageError('La dirección de la imagen debe ser un objeto.', {'brief': 'invalid'})
    try:
        return TextImageBrief.model_validate(brief)
    except ValidationError as exc:
        fields = _failures(exc)
        raise EstudioImageError('Dirección de imagen no válida: ' + ', '.join(fields), fields) from None


def _sentence(text: str) -> str:
    return text if text.endswith(('.', '!', '?')) else text + '.'


_REFERENCE_RULE = ('The reference images show the real product: keep it exactly identical (shape, proportions, '
                   'colors, materials, dial, details and any text printed on it); change only the scene, light and '
                   'composition described.')


_KIND_EN = {'Personaje': 'character', 'Producto u objeto': 'product', 'Lugar': 'place'}
_ELEMENTS_RULE = ('Each named element must look exactly like its reference images (same face and body for a character, '
                  'same product with every detail and printed text, same place).')


def _prompt(brief: TextImageBrief, with_references: bool = False, reference_notes: tuple = ()) -> str:
    return ' '.join((
        _OPENING,
        *((_REFERENCE_RULE,) if with_references else ()),
        *((_ELEMENTS_RULE, *reference_notes) if reference_notes else ()),
        f'Subject: {_sentence(brief.subject)}',
        f'Setting: {_sentence(brief.setting)}',
        f'Composition: {_sentence(brief.composition)} Format: {_ASPECT_WORDS[brief.aspectRatio]}.',
        f'Lighting: {_sentence(brief.lighting)}',
        f'Style: {_sentence(brief.style)}',
        *_LIMITS))


DirectedEstudioImage = DirectedEstudioMedia
IMAGE_QUALITY = 'media'   # «Auto (Uony)»: la calidad media del catálogo (model_catalog.resolve_quality).


QUALITY_LABELS = {'alta': 'Calidad alta', 'media': 'Calidad media', 'baja': 'Calidad baja'}
# 12-12 (dueño, como Flow): ya no hay calidades a la vista; sin modelo elegido, la tarjeta dice «Auto (Uony)».
AUTO_LABEL = 'Auto (Uony)'


def image_models() -> frozenset:
    """Los modelos de imagen que este contrato sabe usar Y tienen precio en la tabla (si no, la cotización fallaría
    cerrada): los que el cliente puede elegir en Estudio."""
    return frozenset(set(image_rates()[2]) & set(IMAGE_MODELS))


def image_model(quality: str = IMAGE_QUALITY, model: str | None = None) -> str:
    """El modelo elegido por el cliente (12-12, como Flow) si se puede usar; si no, «Auto (Uony)»: el de la calidad."""
    supported = image_models()
    if model and model in supported:
        return model
    return resolve_quality('imagen', quality, supported or None)


def _chosen_image_model(parsed) -> str:
    return image_model(parsed.quality, parsed.model) if parsed.model else image_model(parsed.quality)


def compile_estudio_text_image(brief: TextImageBrief | dict, *, project: str,
                               references: tuple = (), reference_notes: tuple = ()) -> DirectedEstudioMedia:
    """Dirección «imagen desde texto»: 1 imagen a 1K con el modelo del alias `imagen.rapida`, sin entradas."""
    parsed = parse_text_image_brief(brief)
    if project != AUDITED_PROJECT:
        raise EstudioImageError('El proyecto Google no coincide con la capacidad auditada.')
    wanted = bool(parsed.referencePhotos or parsed.elements)
    if (wanted != bool(references) or len(references) > 14
            or (not parsed.elements and len(references) != len(parsed.referencePhotos))):
        raise EstudioImageError('Las fotos de referencia no corresponden al brief.')
    prompt = _prompt(parsed, bool(references), tuple(reference_notes))
    try:
        if references:
            request = image_reference_request(project, _chosen_image_model(parsed), prompt, tuple(references),
                                              aspect_ratio=parsed.aspectRatio)
        else:
            request = image_request(project, _chosen_image_model(parsed), prompt, aspect_ratio=parsed.aspectRatio)
    except ValueError as exc:
        raise EstudioImageError('La petición de imagen no es válida.') from exc
    if bool(request.input_manifest) != bool(references):
        raise EstudioImageError('La imagen desde texto no admite entradas.')
    return directed_media(
        'image', director_version=_DIRECTOR_VERSION, director_source_sha256=_DIRECTOR_SOURCE_SHA256,
        brief=parsed, request=request, limits=image_limits(parsed.aspectRatio),
        strategy={'schemaVersion': 1, 'kind': 'estudio_text_image', 'directorVersion': _DIRECTOR_VERSION,
                  'brief': parsed.model_dump(mode='json'), 'prompt': prompt})


def image_card(thread_id: str, brief: TextImageBrief, quote_id, max_eur) -> dict:
    """`estudioCard` kind='plan' card-safe de la imagen (cabe en la 148: sin durationSec ni escenas de vídeo)."""
    return {
        'kind': 'plan', 'threadId': thread_id, 'title': brief.titleEs,
        'meta': {'format': 'Imagen', 'scenes': 1, 'aspect': brief.aspectRatio,
                 'resolution': VERIFIED_IMAGE_SIZE, 'engineLabel': 'Imagen con IA de Google'},
        # La calidad va en el subtítulo: la 148 no admite claves nuevas en meta.
        'scenes': [{'index': 1, 'title': brief.summaryEs, 'subtitle': display_name(brief.model) if brief.model else AUTO_LABEL}],
        'items': [{'index': 1, 'title': 'Imagen', 'state': 'enCola'}],
        'maxEur': max_eur,
        'payer': 'customer_google_project',
        'quoteId': quote_id,
    }


_CLOUD_NOT_READY = {'error': 'cloud_not_ready', 'message': 'Conecta tu Google Cloud para crear la imagen.'}
_BRIEF_INVALID = {'error': 'brief_invalid', 'message': 'No se pudo preparar esa imagen.'}
EstudioImageQuoteError = EstudioMediaQuoteError


def quote_estudio_text_image(c, *, settings, user: dict, thread_id: str, brief,
                             now: datetime | None = None, issue_request_id: UUID | None = None) -> dict:
    """Cotiza la imagen en el hilo Estudio dedicado y devuelve su tarjeta «Para crear» (sin proyectar). Con
    referencePhotos, las fotos propias del cliente entran como referencias (manifiesto de inputs propios)."""
    photos: tuple = ()
    notes: list[str] = []
    try:
        parsed_brief = parse_text_image_brief(brief)
        numbers, handles = parsed_brief.referencePhotos, parsed_brief.elements
    except EstudioMediaError:
        numbers, handles = [], []   # el error de brief lo da quote_estudio_media con sus campos
    if handles:
        from .creative_estudio_photos import elements_by_handle
        try:
            elements = elements_by_handle(c, user, handles)
        except ValueError:
            raise EstudioMediaQuoteError({**_BRIEF_INVALID, 'message': 'No encuentro ese elemento o no tiene fotos.',
                                          'fields': {'elements': 'invalid'}}) from None
        for element in elements:
            first = len(photos) + 1
            photos += element.photos
            last = len(photos)
            span = f'{first}' if first == last else f'{first}-{last}'
            notes.append(f'Reference image{"s" if first != last else ""} {span}: '
                         f'{_KIND_EN.get(element.kind, "element")} "{element.handle[1:]}".')
    if numbers:
        from .creative_estudio_photos import photos_by_number
        try:
            photos += photos_by_number(c, user, numbers)
        except ValueError:
            raise EstudioMediaQuoteError({**_BRIEF_INVALID, 'fields': {'referencePhotos': 'invalid'}}) from None
    if len(photos) > 14:
        raise EstudioMediaQuoteError({**_BRIEF_INVALID, 'message': 'Son demasiadas fotos de referencia (máximo 14).',
                                      'fields': {'elements': 'too_many'}})
    references = tuple(photo.reference for photo in photos)
    reference_notes = tuple(notes)

    def compile_(parsed, *, project):
        return compile_estudio_text_image(parsed, project=project, references=references,
                                          reference_notes=reference_notes)

    return quote_estudio_media(
        c, settings=settings, user=user, thread_id=thread_id, brief=brief, parse=parse_text_image_brief,
        compile_=compile_, card=image_card, cloud_not_ready=_CLOUD_NOT_READY,
        brief_invalid=_BRIEF_INVALID, now=now, issue_request_id=issue_request_id,
        asset_ids=tuple(photo.asset_id for photo in photos))
