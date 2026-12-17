"""Herramienta de Uony en el chat ESCRITO: la imagen con IA de Google (Nano Banana), paso 1 del 10-12-2026.

Gemela de `prepare_text_video` (creative_text_video_tool): el cliente pide una imagen por escrito y Uony rellena el
brief (`TextImageBrief`) con `prepare_image`. La herramienta solo VALIDA el brief y lo guarda en memoria: no lee ni
escribe la base, no cotiza, no autoriza y no gasta. La cotización la hace el servidor en `finish()`, bajo el lease
del turno (`commit`), con un `issue_request_id` ESTABLE por turno; proyecta la tarjeta «Para crear» y escribe la
respuesta del turno: la imagen en español, el formato, el precio y «pulsa Crear». Nunca «creada».

Puerta del dinero: igual que el vídeo. «Crear» es el clic del cliente (authorize + confirmación client_explicit).
D-PROTECCIÓN: al modelo vuelve solo {prepared o error, message y fields}; al navegador, la tarjeta card-safe.
Solo turnos escritos y solo la lista piloto del Estudio (la de /quote).
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from uuid import NAMESPACE_URL, uuid5

from .creative_clips_only_plan_bootstrap import estudio_clip_thread_id
from .creative_clips_only_quote_route import _PILOT_ONLY, _QUOTE_FAILED
from .creative_estudio_card import EstudioCardError, project_estudio_card, thread_fits_card
from .creative_estudio_image import (EstudioImageError, EstudioImageQuoteError,
                                     parse_text_image_brief, quote_estudio_text_image)
from .creative_text_video_tool import _card_safe, _model_view

logger = logging.getLogger(__name__)

TOOL_NAME = 'prepare_image'
PENDING_REPLY = 'Te preparo la tarjeta de la imagen con su precio.'

DECLARATION = {
    'name': TOOL_NAME,
    'description': (
        'Prepara UNA imagen que el cliente pide por escrito (por ejemplo, su producto en un escenario, una foto '
        'para la ficha o para redes): el servidor calcula el precio máximo y le muestra una tarjeta «Para crear». '
        'No crea la imagen, no autoriza ni gasta: solo el cliente la crea al aprobarla («Crear» o un sí en el chat). Sale a 1K, fotorrealista, '
        'en la proporción que elijas. Las personas, solo adultas (manos, muñeca o un personaje del cliente valen); nunca niños ni famosos. Sin logotipos ni marcas que el cliente no '
        'haya descrito, sin testimonios ni precios. Los campos de la imagen van en inglés; titleEs y summaryEs, en '
        'español.'),
    'parameters': {'type': 'OBJECT', 'properties': {
        'subject': {'type': 'STRING', 'description': 'En inglés: qué se ve, el producto o sujeto principal y sus detalles. De 8 a 400 caracteres.'},
        'setting': {'type': 'STRING', 'description': 'En inglés: el fondo, la superficie o el lugar. De 8 a 400 caracteres.'},
        'composition': {'type': 'STRING', 'description': 'En inglés: encuadre y punto de vista. De 8 a 300 caracteres.'},
        'lighting': {'type': 'STRING', 'description': 'En inglés: la luz. De 8 a 300 caracteres.'},
        'style': {'type': 'STRING', 'description': 'En inglés: estilo, color y acabado. De 8 a 300 caracteres.'},
        'aspectRatio': {'type': 'STRING', 'enum': ['1:1', '4:5', '3:4', '4:3', '16:9', '9:16'],
                        'description': ('1:1 ficha de producto o Amazon; 4:5 publicación de Instagram o Facebook; '
                                        '9:16 historias, reels o TikTok; 16:9 portada o YouTube; 3:4 y 4:3, otros. '
                                        'Si la imagen es la de partida de un vídeo (storyboard, un plano, '
                                        '«anímala»), 16:9 (o 9:16 si el vídeo es vertical): con otra proporción el '
                                        'vídeo sale con bandas negras.')},
        'referencePhotos': {'type': 'ARRAY', 'items': {'type': 'INTEGER'},
                            'description': ('Números (de list_estudio_photos) de las fotos del cliente que deben usarse '
                                            'como referencia del producto, de 1 a 14. Úsalo siempre que el cliente haya '
                                            'subido fotos de su producto: así el producto sale idéntico. Vacío si no hay.')},
        'elements': {'type': 'ARRAY', 'items': {'type': 'STRING'},
                     'description': ('Los Elementos del Estudio que el cliente cita con @ (personaje, producto u objeto, '
                                     'lugar), tal como los escribe, p. ej. «@KheledAutomatic». Sus fotos entran como '
                                     'referencia y salen idénticos. Hasta 6. Vacío si no cita ninguno.')},
        'quality': {'type': 'STRING', 'enum': ['alta', 'media', 'baja'],
                    'description': ('La calidad que eligió el cliente: alta (la más avanzada), media o baja (la más '
                                     'económica). Si no eligió o pidió hacerlo todo automático, media.')},
        'titleEs': {'type': 'STRING', 'description': 'En español: título corto de la tarjeta. De 3 a 80 caracteres.'},
        'summaryEs': {'type': 'STRING', 'description': 'En español: la imagen en una frase, para el cliente. De 8 a 120 caracteres.'},
    }, 'required': ['subject', 'setting', 'composition', 'lighting', 'style', 'aspectRatio', 'titleEs', 'summaryEs']},
}

_PREPARED = {'prepared': True, 'message': (
    'La imagen queda preparada. El servidor contestará al cliente con la imagen, el formato y el precio máximo en la '
    'tarjeta «Para crear». No anuncies el precio ni digas que la imagen está creada: solo el cliente la crea '
    'pulsando «Crear».')}
_WRITTEN_ONLY = {'error': 'written_only', 'message': 'Las imágenes se preparan en el chat escrito.'}
_ONE_IMAGE = {'error': 'one_image', 'message': 'Este mensaje ya tiene una imagen preparada.'}
_BRIEF_INVALID = ('Corrige los campos indicados y vuelve a prepararla. Motivos: too_long o too_short, longitud; '
                  'missing, falta; not_allowed, campo o texto no admitido; invalid, formato no válido.')
_ASPECTS = {'1:1': 'cuadrada (1:1)', '4:5': 'vertical (4:5)', '3:4': 'vertical (3:4)', '4:3': 'horizontal (4:3)',
            '16:9': 'horizontal (16:9)', '9:16': 'vertical (9:16)'}


def quote_request_id(request_id):
    """`issue_request_id` ESTABLE de la cotización del turno: el mismo turno, la misma cotización."""
    return uuid5(NAMESPACE_URL, f'uonify:text-image-quote:{request_id}')


def server_reply(card: dict) -> str:
    """El texto del turno, escrito por el servidor a partir de la tarjeta ya proyectada. Nunca «creada»."""
    meta = card['meta']
    scene = card['scenes'][0]['title']
    scene = scene if scene.endswith(('.', '!', '?', '…')) else scene + '.'
    shape = f"Es una imagen {_ASPECTS.get(meta['aspect'], meta['aspect'])} a {meta['resolution']}."
    price = card.get('maxEur')
    if price:
        close = (f"Como máximo cuesta ≈ {price.replace('.', ',')} € y lo paga tu proyecto de Google. "
                 'Si te encaja, dime «sí» o pulsa «Crear» en la tarjeta; si quieres cambiar algo, dímelo.')
    else:
        close = 'Todavía no puedo darte su precio y, sin precio, no se puede crear. Pídemela de nuevo en un rato.'
    return f'Te propongo esta imagen: {scene} {shape} {close}'


@dataclass(frozen=True)
class TextImageOutcome:
    reply: str
    card: dict | None


class TextImageTools:
    """El brief de la imagen de este turno, preparado en memoria. Cerrado hasta que el worker lo habilita."""

    def __init__(self, thread_id):
        self.thread_id = thread_id if isinstance(thread_id, str) and thread_id else None
        self.enabled = False
        self.prepared = None

    def enable(self, settings, user) -> None:
        self.enabled = str(user['id']) in getattr(settings, 'creative_upload_pilot_user_ids', ())

    def call(self, args, *, written: bool) -> dict:
        if not written:
            return dict(_WRITTEN_ONLY)
        if not self.enabled:
            return dict(_PILOT_ONLY)
        if not self.thread_id or not thread_fits_card(estudio_clip_thread_id(self.thread_id)):
            return dict(_QUOTE_FAILED)
        try:
            brief = parse_text_image_brief(args)
        except EstudioImageError as error:
            return _model_view({'error': 'brief_invalid', 'message': _BRIEF_INVALID, 'fields': error.fields})
        card_thread = estudio_clip_thread_id(self.thread_id)
        unsafe = {field: 'not_allowed' for field in ('titleEs', 'summaryEs')
                  if not _card_safe(card_thread, getattr(brief, field))}
        if unsafe:
            return _model_view({'error': 'brief_invalid', 'message': _BRIEF_INVALID, 'fields': unsafe})
        if self.prepared is not None and self.prepared != brief:
            return dict(_ONE_IMAGE)
        self.prepared = brief
        return _model_view(_PREPARED)

    def commit(self, c, *, settings, user, request_id) -> TextImageOutcome | None:
        """En `finish()`, con la conexión y el lease del turno: cotiza y devuelve el texto y la tarjeta."""
        if self.prepared is None:
            return None
        try:
            with c.transaction():
                card = quote_estudio_text_image(
                    c, settings=settings, user=user, thread_id=estudio_clip_thread_id(self.thread_id),
                    brief=self.prepared, issue_request_id=quote_request_id(request_id))
                card = project_estudio_card(card)
        except EstudioImageQuoteError as error:
            logger.warning('Imagen sin tarjeta: error=%s', error.detail['error'])
            return TextImageOutcome(error.detail['message'], None)
        except EstudioCardError:
            logger.warning('Imagen sin tarjeta: error=card_unsafe')
            return TextImageOutcome(_QUOTE_FAILED['message'], None)
        return TextImageOutcome(server_reply(card), card)
