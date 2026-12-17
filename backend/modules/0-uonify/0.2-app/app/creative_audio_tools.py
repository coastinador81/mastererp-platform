"""Herramientas de Uony en el chat ESCRITO: voz en off y música con IA de Google, paso 2 del 10-12-2026.

Gemelas de `prepare_image` (creative_text_image_tool): Uony rellena el brief con `prepare_voiceover` o
`prepare_music`; la herramienta solo VALIDA y guarda el brief en memoria (no lee ni escribe la base, no cotiza, no
autoriza, no gasta). En `finish()`, bajo el lease del turno, el servidor cotiza con un `issue_request_id` ESTABLE por
turno, proyecta la tarjeta «Para crear» y escribe la respuesta. Nunca «creada»: solo el cliente crea con «Crear».
Solo turnos escritos y solo la lista piloto del Estudio.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from uuid import NAMESPACE_URL, uuid5

from .creative_clips_only_plan_bootstrap import estudio_clip_thread_id
from .creative_clips_only_quote_route import _PILOT_ONLY, _QUOTE_FAILED
from .creative_estudio_audio import (VOICE_LABELS, EstudioAudioError, parse_music_brief, parse_voiceover_brief,
                                     quote_estudio_music, quote_estudio_voiceover)
from .creative_estudio_card import EstudioCardError, project_estudio_card, thread_fits_card
from .creative_estudio_media import EstudioMediaQuoteError
from .creative_media_limits import MUSIC_CLIP_SECONDS, VOICE_MAX_BYTES
from .creative_text_video_tool import _card_safe, _model_view

logger = logging.getLogger(__name__)

VOICE_TOOL = 'prepare_voiceover'
MUSIC_TOOL = 'prepare_music'
VOICE_PENDING = 'Te preparo la tarjeta de la voz en off con su precio.'
MUSIC_PENDING = 'Te preparo la tarjeta de la música con su precio.'

_CARD_FIELDS = {
    'titleEs': {'type': 'STRING', 'description': 'En español: título corto de la tarjeta. De 3 a 80 caracteres.'},
    'summaryEs': {'type': 'STRING', 'description': 'En español: la pieza en una frase, para el cliente. De 8 a 120 caracteres.'},
}

VOICE_DECLARATION = {
    'name': VOICE_TOOL,
    'description': (
        'Prepara UNA voz en off en español de España que el cliente pide por escrito (por ejemplo, la narración de '
        'un vídeo o un anuncio). El servidor calcula el precio máximo y le muestra una tarjeta «Para crear». No la '
        'crea, no autoriza ni gasta: solo el cliente la crea al aprobarla («Crear» o un sí en el chat). El guion se lee TAL CUAL: escríbelo '
        'completo, en español, sin acotaciones ni indicaciones entre paréntesis, y acuérdalo antes con el cliente. '
        'Voces: Kore (mujer, cálida), Aoede (mujer, enérgica), Charon (hombre, grave), Puck (hombre, cercana).'),
    'parameters': {'type': 'OBJECT', 'properties': {
        'script': {'type': 'STRING', 'description': f'En español: el texto exacto que se leerá. De 8 a {VOICE_MAX_BYTES} bytes.'},
        'voice': {'type': 'STRING', 'enum': list(VOICE_LABELS), 'description': 'La voz elegida.'},
        **_CARD_FIELDS,
    }, 'required': ['script', 'voice', 'titleEs', 'summaryEs']},
}

MUSIC_DECLARATION = {
    'name': MUSIC_TOOL,
    'description': (
        f'Prepara UNA música instrumental original de unos {MUSIC_CLIP_SECONDS} segundos que el cliente pide por '
        'escrito (por ejemplo, el fondo de un vídeo de producto). El servidor calcula el precio máximo y le muestra '
        'una tarjeta «Para crear». No la crea, no autoriza ni gasta: solo el cliente la crea al aprobarla («Crear» o un sí en el chat). Sin '
        'voces ni letra, sin imitar artistas ni canciones reales. Los campos musicales van en inglés; titleEs y '
        'summaryEs, en español.'),
    'parameters': {'type': 'OBJECT', 'properties': {
        'mood': {'type': 'STRING', 'description': 'En inglés: la sensación (calm, uplifting, epic…). De 3 a 200 caracteres.'},
        'genre': {'type': 'STRING', 'description': 'En inglés: el estilo (lo-fi, cinematic, acoustic pop…). De 3 a 200 caracteres.'},
        'instruments': {'type': 'STRING', 'description': 'En inglés: instrumentos principales. De 3 a 300 caracteres.'},
        'tempo': {'type': 'STRING', 'description': 'En inglés: el tempo (slow, medium 100 bpm…). De 3 a 100 caracteres.'},
        'use': {'type': 'STRING', 'description': 'En inglés: para qué es (background for a watch product video…). De 3 a 300 caracteres.'},
        **_CARD_FIELDS,
    }, 'required': ['mood', 'genre', 'instruments', 'tempo', 'use', 'titleEs', 'summaryEs']},
}

_BRIEF_INVALID = ('Corrige los campos indicados y vuelve a prepararla. Motivos: too_long o too_short, longitud; '
                  'missing, falta; not_allowed, campo o texto no admitido; invalid, formato no válido.')
_WRITTEN_ONLY = {'error': 'written_only', 'message': 'La voz en off y la música se preparan en el chat escrito.'}


def _close(card: dict, what: str) -> str:
    price = card.get('maxEur')
    if price:
        return (f"Como máximo cuesta ≈ {price.replace('.', ',')} € y lo paga tu proyecto de Google. "
                'Si te encaja, dime «sí» o pulsa «Crear» en la tarjeta; si quieres cambiar algo, dímelo.')
    return f'Todavía no puedo darte su precio y, sin precio, no se puede crear. Pídeme {what} de nuevo en un rato.'


def _sentence(text: str) -> str:
    return text if text.endswith(('.', '!', '?', '…')) else text + '.'


def voice_reply(card: dict) -> str:
    scene = card['scenes'][0]
    return (f"Te propongo esta voz en off: {_sentence(scene['title'])} "
            f"{scene.get('subtitle', 'Voz')}, en español y en MP3. {_close(card, 'la voz en off')}")


def music_reply(card: dict) -> str:
    scene = card['scenes'][0]
    return (f"Te propongo esta música: {_sentence(scene['title'])} Es instrumental, de unos "
            f"{card['meta'].get('durationSec', MUSIC_CLIP_SECONDS)} segundos, en MP3. {_close(card, 'la música')}")


@dataclass(frozen=True)
class AudioOutcome:
    reply: str
    card: dict | None


@dataclass(frozen=True)
class _Kind:
    name: str
    namespace: str
    parse: object
    quote: object
    reply: object
    prepared: str
    one: str


_VOICE = _Kind('voice', 'uonify:voiceover-quote:', parse_voiceover_brief, quote_estudio_voiceover, voice_reply,
               'La voz en off', 'Este mensaje ya tiene una voz en off preparada.')
_MUSIC = _Kind('music', 'uonify:music-quote:', parse_music_brief, quote_estudio_music, music_reply,
               'La música', 'Este mensaje ya tiene una música preparada.')


class _AudioTools:
    """El brief de este turno, preparado en memoria. Cerrado hasta que el worker lo habilita."""
    kind: _Kind

    def __init__(self, thread_id):
        self.thread_id = thread_id if isinstance(thread_id, str) and thread_id else None
        self.enabled = False
        self.prepared = None

    def enable(self, settings, user) -> None:
        self.enabled = str(user['id']) in getattr(settings, 'creative_upload_pilot_user_ids', ())

    def quote_request_id(self, request_id):
        return uuid5(NAMESPACE_URL, f'{self.kind.namespace}{request_id}')

    def call(self, args, *, written: bool) -> dict:
        if not written:
            return dict(_WRITTEN_ONLY)
        if not self.enabled:
            return dict(_PILOT_ONLY)
        if not self.thread_id or not thread_fits_card(estudio_clip_thread_id(self.thread_id)):
            return dict(_QUOTE_FAILED)
        try:
            brief = self.kind.parse(args)
        except EstudioAudioError as error:
            return _model_view({'error': 'brief_invalid', 'message': _BRIEF_INVALID, 'fields': error.fields})
        card_thread = estudio_clip_thread_id(self.thread_id)
        unsafe = {field: 'not_allowed' for field in ('titleEs', 'summaryEs')
                  if not _card_safe(card_thread, getattr(brief, field))}
        if unsafe:
            return _model_view({'error': 'brief_invalid', 'message': _BRIEF_INVALID, 'fields': unsafe})
        if self.prepared is not None and self.prepared != brief:
            return {'error': 'one_piece', 'message': self.kind.one}
        self.prepared = brief
        return _model_view({'prepared': True, 'message': (
            f'{self.kind.prepared} queda preparada. El servidor contestará al cliente con la pieza y el precio '
            'máximo en la tarjeta «Para crear». No anuncies el precio ni digas que está creada: solo el cliente la '
            'crea pulsando «Crear».')})

    def commit(self, c, *, settings, user, request_id) -> AudioOutcome | None:
        """En `finish()`, con la conexión y el lease del turno: cotiza y devuelve el texto y la tarjeta."""
        if self.prepared is None:
            return None
        try:
            with c.transaction():
                card = self.kind.quote(
                    c, settings=settings, user=user, thread_id=estudio_clip_thread_id(self.thread_id),
                    brief=self.prepared, issue_request_id=self.quote_request_id(request_id))
                card = project_estudio_card(card)
        except EstudioMediaQuoteError as error:
            logger.warning('%s sin tarjeta: error=%s', self.kind.name, error.detail['error'])
            return AudioOutcome(error.detail['message'], None)
        except EstudioCardError:
            logger.warning('%s sin tarjeta: error=card_unsafe', self.kind.name)
            return AudioOutcome(_QUOTE_FAILED['message'], None)
        return AudioOutcome(self.kind.reply(card), card)


class VoiceoverTools(_AudioTools):
    kind = _VOICE


class MusicTools(_AudioTools):
    kind = _MUSIC
