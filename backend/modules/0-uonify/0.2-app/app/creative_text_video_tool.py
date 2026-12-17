"""Herramienta de Uony en el chat ESCRITO: el vídeo desde texto (paso 5 del vídeo desde texto, dueño 28-11-2026).

El cliente escribe el vídeo que quiere, sin foto, y Uony rellena el brief del director (`TextVideoBrief`) con
`prepare_text_video`. La herramienta solo VALIDA el brief y lo guarda en memoria: no lee ni escribe la base, no
cotiza, no autoriza y no gasta (por eso ADK la admite, como las demás preparaciones en memoria). La cotización la
hace el servidor en `finish()`, bajo el lease del turno y en su misma transacción (`commit`): cotiza en el hilo
Estudio dedicado con un `issue_request_id` ESTABLE por turno (REA, O1), proyecta la tarjeta «Para crear» con la
lista cerrada del contrato y escribe la respuesta del turno: la escena en español, los 8 s, el formato, el precio y
«pulsa Crear». Nunca «creado».

Puerta del dinero: el modelo no tiene ninguna herramienta para autorizar ni confirmar. «Crear» es el clic del
cliente en la tarjeta (authorize más su confirmación client_explicit del motor 090).

D-PROTECCIÓN: al modelo vuelve solo {prepared o error, message y fields (campo: motivo, sin valores)}, pasado por
el guard de salida del Estudio; al navegador, solo la tarjeta card-safe (título y escena en español, € y quoteId)
y el texto del servidor. La instrucción en inglés, la plantilla y los límites no salen del servidor.

Solo turnos escritos: el worker no la declara en un encargo hablado (no está en LIVE_HANDOFF_ALLOWED_TOOLS) y la
herramienta lo vuelve a comprobar. Solo para la lista piloto del Estudio, la misma de /quote.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from uuid import NAMESPACE_URL, uuid5

from fastapi import HTTPException

from .creative_clips_only_plan_bootstrap import estudio_clip_thread_id
from .creative_clips_only_quote_route import _PILOT_ONLY, _QUOTE_FAILED
from .creative_clips_only_text_direction import (ClipsOnlyTextDirectionError,
                                                 parse_text_video_brief)
from .creative_clips_only_text_quote import (ClipsOnlyTextQuoteError,
                                             quote_clips_only_text_video)
from .creative_estudio_agent_tools import guard_model_output
from .creative_estudio_card import (EstudioCardError, project_estudio_card,
                                    thread_fits_card, validate_estudio_card)

logger = logging.getLogger(__name__)

TOOL_NAME = 'prepare_text_video'
# Lo que el modelo puede seguir leyendo con un vídeo ya preparado en el turno (como con el plan creativo).
READS_AFTER_VIDEO = ('get_connection_status', 'get_product', 'get_product_materials', 'list_products')
# Respuesta provisional del turno (ADK la devuelve sin otra llamada al modelo; el clásico, igual).
# `finish()` la sustituye siempre por el texto del servidor.
PENDING_REPLY = 'Te preparo la tarjeta del vídeo con su precio.'

DECLARATION = {
    'name': TOOL_NAME,
    'description': (
        'Prepara un vídeo que el cliente describe por escrito, sin foto: el servidor calcula el precio máximo y '
        'le muestra una tarjeta «Para crear» con la escena. No crea el vídeo, no autoriza ni gasta: solo el cliente '
        'lo crea al aprobarlo («Crear» o un sí en el chat). Es UN plano de 4, 6 u 8 segundos (el máximo del modelo; 8 si el cliente no dice otra cosa), '
        'horizontal o vertical, con sonido sin voces. Un vídeo más largo no tiene límite: se hace con varios planos que se unen '
        'en el montaje de Uonify; nunca digas que los vídeos solo pueden durar 8 segundos. Las personas, solo '
        'adultas (manos, muñeca o un personaje valen); nunca niños ni famosos. Sin texto en pantalla, sin logotipos ni marcas reales y sin testimonios. Los campos de la '
        'escena van en inglés; titleEs y summaryEs, en español.'),
    'parameters': {'type': 'OBJECT', 'properties': {
        'scene': {'type': 'STRING', 'description': 'En inglés: qué se ve (sujeto, lugar y encuadre). De 8 a 320 caracteres.'},
        'action': {'type': 'STRING', 'description': 'En inglés: qué pasa durante el plano. De 8 a 640 caracteres.'},
        'camera': {'type': 'STRING', 'enum': ['hold', 'follow', 'reveal', 'motivated_move'],
                   'description': ('hold: cámara fija; follow: sigue al sujeto; reveal: movimiento lento que descubre '
                                   'la escena; motivated_move: se mueve solo cuando la acción lo pide.')},
        'cameraDetail': {'type': 'STRING', 'description': 'Opcional, en inglés: un matiz de cámara. De 8 a 200 caracteres.'},
        'style': {'type': 'STRING', 'description': 'En inglés: estilo visual, luz y color. De 8 a 240 caracteres.'},
        'sound': {'type': 'STRING', 'description': ('En inglés: sonido ambiente, efectos o música instrumental, sin voces '
                                                    'ni canto. De 8 a 240 caracteres.')},
        'ending': {'type': 'STRING', 'description': 'En inglés: cómo acaba el plano. De 8 a 420 caracteres.'},
        'quality': {'type': 'STRING', 'enum': ['alta', 'media', 'baja'],
                    'description': ('La calidad que eligió el cliente: alta (la mejor, más cara), media o baja (rápida '
                                    'y económica). Si no eligió o pidió hacerlo todo automático, media.')},
        'aspectRatio': {'type': 'STRING', 'enum': ['16:9', '9:16'],
                        'description': 'Horizontal (16:9, por defecto) o vertical (9:16, para redes como TikTok o Reels).'},
        'durationSeconds': {'type': 'INTEGER',
                            'description': 'Segundos del plano: solo 4, 6 u 8 (por defecto 8, el máximo).'},
        'titleEs': {'type': 'STRING', 'description': 'En español: título corto de la tarjeta. De 3 a 80 caracteres.'},
        'summaryEs': {'type': 'STRING', 'description': 'En español: la escena en una frase, para el cliente. De 8 a 120 caracteres.'},
    }, 'required': ['scene', 'action', 'camera', 'style', 'sound', 'ending', 'titleEs', 'summaryEs']},
}

_PREPARED = {'prepared': True, 'message': (
    'El vídeo queda preparado. El servidor contestará al cliente con la escena, la duración, el formato y el precio '
    'máximo en la tarjeta «Para crear». No anuncies el precio ni digas que el vídeo está creado: solo el cliente lo '
    'crea pulsando «Crear».')}
_WRITTEN_ONLY = {'error': 'written_only', 'message': 'Los vídeos se preparan en el chat escrito.'}
_ONE_VIDEO = {'error': 'one_video', 'message': 'Este mensaje ya tiene un vídeo preparado.'}
_BRIEF_INVALID = ('Corrige los campos indicados y vuelve a prepararlo. Motivos: minors, aparecen niños o menores '
                  '(solo adultos); too_long o too_short, longitud; missing, falta; not_allowed, campo o texto no '
                  'admitido; invalid, formato no válido.')
_ASPECTS = {'16:9': 'en horizontal (16:9)', '9:16': 'en vertical (9:16)'}


def quote_request_id(request_id):
    """`issue_request_id` ESTABLE de la cotización del turno (REA, O1): el mismo turno, la misma cotización."""
    return uuid5(NAMESPACE_URL, f'uonify:text-video-quote:{request_id}')


def _model_view(result: dict) -> dict:
    """El guard de salida del Estudio sobre lo que lee el modelo (sin ids de modelo, sha256 ni gs://)."""
    try:
        return guard_model_output(dict(result))
    except HTTPException as error:
        return error.detail


def _card_safe(thread_id: str, text: str) -> bool:
    """¿Este texto en español puede ir en la tarjeta? Mismo guard que la proyección de la tarjeta."""
    try:
        validate_estudio_card({'kind': 'plan', 'threadId': thread_id, 'title': text})
    except EstudioCardError:
        return False
    return True


def server_reply(card: dict) -> str:
    """El texto del turno, escrito por el servidor a partir de la tarjeta ya proyectada. Nunca «creado»."""
    meta = card['meta']
    scene = card['scenes'][0]['title']
    scene = scene if scene.endswith(('.', '!', '?', '…')) else scene + '.'
    shape = (f"Es un {meta['format'].lower()} de {meta['durationSec']} s, "
             f"{_ASPECTS.get(meta['aspect'], meta['aspect'])} y con sonido.")
    price = card.get('maxEur')
    if price:
        close = (f"Como máximo cuesta ≈ {price.replace('.', ',')} € y lo paga tu proyecto de Google. "
                 'Si te encaja, dime «sí» o pulsa «Crear» en la tarjeta; si quieres cambiar algo, dímelo.')
    else:
        close = 'Todavía no puedo darte su precio y, sin precio, no se puede crear. Pídemelo de nuevo en un rato.'
    return f'Te propongo este vídeo: {scene} {shape} {close}'


@dataclass(frozen=True)
class TextVideoOutcome:
    """Lo que `finish()` guarda con el turno: el texto del servidor y la tarjeta (None si no hay cotización)."""
    reply: str
    card: dict | None


class TextVideoTools:
    """El brief del vídeo de este turno, preparado en memoria. Cerrado hasta que el worker lo habilita."""

    def __init__(self, thread_id):
        self.thread_id = thread_id if isinstance(thread_id, str) and thread_id else None
        self.enabled = False
        self.prepared = None

    def enable(self, settings, user) -> None:
        """Turno escrito del worker: abre la herramienta solo a la lista piloto del Estudio (la de /quote)."""
        self.enabled = str(user['id']) in getattr(settings, 'creative_upload_pilot_user_ids', ())

    def call(self, args, *, written: bool) -> dict:
        if not written:
            return dict(_WRITTEN_ONLY)
        if not self.enabled:
            return dict(_PILOT_ONLY)
        if not self.thread_id or not thread_fits_card(estudio_clip_thread_id(self.thread_id)):
            # Sin hilo, o con uno que la tarjeta no admite (H2: 64 hexadecimales seguidos, que la migración 148
            # también rechaza en threadId). Corregir el brief no lo arregla: no se prepara nada, el turno contesta
            # sin tarjeta y nunca llega a guardar una que la base rechazaría.
            return dict(_QUOTE_FAILED)
        try:
            brief = parse_text_video_brief(args)
        except ClipsOnlyTextDirectionError as error:
            return _model_view({'error': 'brief_invalid', 'message': _BRIEF_INVALID, 'fields': error.fields})
        card_thread = estudio_clip_thread_id(self.thread_id)
        unsafe = {field: 'not_allowed' for field in ('titleEs', 'summaryEs')
                  if not _card_safe(card_thread, getattr(brief, field))}
        if unsafe:
            return _model_view({'error': 'brief_invalid', 'message': _BRIEF_INVALID, 'fields': unsafe})
        if self.prepared is not None and self.prepared != brief:
            return dict(_ONE_VIDEO)
        self.prepared = brief
        return _model_view(_PREPARED)

    def commit(self, c, *, settings, user, request_id) -> TextVideoOutcome | None:
        """En `finish()`, con la conexión y el lease del turno: cotiza y devuelve el texto y la tarjeta.

        Todo en un savepoint de la transacción del turno: si la cotización o la proyección fallan, no queda nada
        escrito y el turno contesta con el mensaje card-safe del fallo. Un error de la base no se captura: el turno
        falla entero, como cualquier otro."""
        if self.prepared is None:
            return None
        try:
            with c.transaction():
                card = quote_clips_only_text_video(
                    c, settings=settings, user=user, thread_id=estudio_clip_thread_id(self.thread_id),
                    brief=self.prepared, issue_request_id=quote_request_id(request_id))
                card = project_estudio_card(card)
        except ClipsOnlyTextQuoteError as error:
            logger.warning('Vídeo desde texto sin tarjeta: error=%s', error.detail['error'])
            return TextVideoOutcome(error.detail['message'], None)
        except EstudioCardError:
            logger.warning('Vídeo desde texto sin tarjeta: error=card_unsafe')
            return TextVideoOutcome(_QUOTE_FAILED['message'], None)
        return TextVideoOutcome(server_reply(card), card)
