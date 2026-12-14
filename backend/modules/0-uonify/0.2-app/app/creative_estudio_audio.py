"""Voz en off (Chirp 3 HD) y música (Lyria 3 Clip) del Estudio, sobre el motor 090 del clip. Directores y cotización.

Paso 2 del plan «Activar vídeo, imagen, voz y música en Estudio» (dueña, 10-12-2026). Uony rellena el brief en el
chat escrito y este módulo compone EN EL SERVIDOR la petición a Google y la tarjeta «Para crear» en español:
  * voz en off: el guion en español (≤ 5.000 bytes, el tope de una petición de Cloud TTS) con una de las voces
    Chirp 3 HD de es-ES que ofrece Uony; se cobra por caracteres;
  * música: un clip instrumental de 30 s de Lyria 3; la instrucción va EN INGLÉS y no sale del servidor (sin
    letra, sin artistas ni canciones reales).
La cadena común (draft, binding, techos de la tabla de precios, gate §H) es la de creative_estudio_media; la
autorización, la confirmación client_explicit, el worker y la entrega a Drive/Biblioteca son las del clip.

PURO salvo las funciones `quote_*`, que escriben en la transacción del llamador. No autoriza ni gasta.
"""
from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import Field, ValidationError, ValidationInfo, field_validator

from .conversation_forms import ui_length
from .creative_cloud_tts_contracts import cloud_tts_request
from .creative_clips_only_text_direction import _clean_text
from .creative_composite_quote import canonical_sha256
from .creative_estudio_media import (DirectedEstudioMedia, EstudioMediaError, directed_media,
                                     quote_estudio_media)
from .creative_media_limits import MUSIC_CLIP_SECONDS, VOICE_MAX_BYTES, VOICES, music_limits, voice_limits
from .creative_music_contracts import music_request
from .creative_planning import AUDITED_PROJECT
from .onboarding import StrictBody

_CARD_TEXT_MAX = {'titleEs': 80, 'summaryEs': 120}
_REASONS = {'missing': 'missing', 'string_too_short': 'too_short', 'string_too_long': 'too_long',
            'extra_forbidden': 'not_allowed', 'literal_error': 'invalid'}
# Cómo describe Uony cada voz en la tarjeta (sin nombres técnicos).
VOICE_LABELS = {'Kore': 'Voz de mujer, cálida', 'Aoede': 'Voz de mujer, enérgica',
                'Charon': 'Voz de hombre, grave', 'Puck': 'Voz de hombre, cercana'}
ENGINE_LABEL = 'Audio con IA de Google'


class EstudioAudioError(EstudioMediaError):
    """Fail-closed: la dirección de la voz o de la música no es válida (no se cotiza nada)."""


class _BriefRule(ValueError):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class _CardText(StrictBody):
    titleEs: str = Field(min_length=3, max_length=_CARD_TEXT_MAX['titleEs'])
    summaryEs: str = Field(min_length=8, max_length=_CARD_TEXT_MAX['summaryEs'])

    @field_validator('titleEs', 'summaryEs')
    @classmethod
    def fits_the_card(cls, value: str, info: ValidationInfo) -> str:
        if ui_length(value) > _CARD_TEXT_MAX[info.field_name]:
            raise _BriefRule('too_long')
        return value


class VoiceoverBrief(_CardText):
    """La voz en off que pide el cliente: el guion EXACTO en español y la voz. `titleEs`/`summaryEs`, tarjeta."""
    script: str = Field(min_length=8, max_length=VOICE_MAX_BYTES)
    voice: Literal['Kore', 'Aoede', 'Charon', 'Puck'] = 'Kore'

    @field_validator('script', 'titleEs', 'summaryEs', mode='before')
    @classmethod
    def plain_text(cls, value):
        return _clean_text(value) if isinstance(value, str) else value

    @field_validator('script')
    @classmethod
    def fits_one_request(cls, value: str) -> str:
        if len(value.encode('utf-8')) > VOICE_MAX_BYTES:
            raise _BriefRule('too_long')
        return value


class MusicBrief(_CardText):
    """La música que pide el cliente. Los campos musicales van EN INGLÉS (se quedan en el servidor)."""
    mood: str = Field(min_length=3, max_length=200)            # sensación: calm, uplifting, epic…
    genre: str = Field(min_length=3, max_length=200)           # estilo: lo-fi, cinematic, acoustic pop…
    instruments: str = Field(min_length=3, max_length=300)     # instrumentos principales
    tempo: str = Field(min_length=3, max_length=100)           # slow, medium 100 bpm…
    use: str = Field(min_length=3, max_length=300)             # para qué: fondo de un anuncio de producto…

    @field_validator('mood', 'genre', 'instruments', 'tempo', 'use', 'titleEs', 'summaryEs', mode='before')
    @classmethod
    def plain_text(cls, value):
        return _clean_text(value) if isinstance(value, str) else value


def _failures(exc: ValidationError, model) -> dict[str, str]:
    failures: dict[str, str] = {}
    for error in exc.errors():
        loc = error.get('loc') or ('brief',)
        field = loc[0] if loc[0] in model.model_fields else 'brief'
        rule = (error.get('ctx') or {}).get('error')
        reason = rule.reason if isinstance(rule, _BriefRule) else _REASONS.get(error['type'], 'invalid')
        failures.setdefault(field, reason)
    return dict(sorted(failures.items())) or {'brief': 'invalid'}


def _parse(model, brief, what: str):
    if isinstance(brief, model):
        return brief
    if not isinstance(brief, dict):
        raise EstudioAudioError(f'La dirección de {what} debe ser un objeto.', {'brief': 'invalid'})
    try:
        return model.model_validate(brief)
    except ValidationError as exc:
        fields = _failures(exc, model)
        raise EstudioAudioError(f'Dirección de {what} no válida: ' + ', '.join(fields), fields) from None


def parse_voiceover_brief(brief) -> VoiceoverBrief:
    return _parse(VoiceoverBrief, brief, 'la voz en off')


def parse_music_brief(brief) -> MusicBrief:
    return _parse(MusicBrief, brief, 'la música')


# --- Voz en off -------------------------------------------------------------------------------------------------
_VOICE_DIRECTOR_VERSION = 'estudio-voiceover/1'
_VOICE_DIRECTOR_SOURCE_SHA256 = canonical_sha256({
    'director': 'estudio_voiceover_director', 'version': _VOICE_DIRECTOR_VERSION, 'schemaVersion': 1,
    'voices': list(VOICES), 'maxTextBytes': VOICE_MAX_BYTES, 'language': 'es-ES', 'encoding': 'MP3',
})


def compile_estudio_voiceover(brief, *, project: str) -> DirectedEstudioMedia:
    """Una voz en off Chirp 3 HD (es-ES, MP3) con el guion tal cual lo aprobó el cliente."""
    parsed = parse_voiceover_brief(brief)
    if project != AUDITED_PROJECT:
        raise EstudioAudioError('El proyecto Google no coincide con la capacidad auditada.')
    try:
        request = cloud_tts_request(project, parsed.script, voice=parsed.voice)
    except ValueError as exc:
        raise EstudioAudioError('La petición de voz no es válida.') from exc
    return directed_media(
        'voice', director_version=_VOICE_DIRECTOR_VERSION, director_source_sha256=_VOICE_DIRECTOR_SOURCE_SHA256,
        brief=parsed, request=request, limits=voice_limits(parsed.voice),
        strategy={'schemaVersion': 1, 'kind': 'estudio_voiceover', 'directorVersion': _VOICE_DIRECTOR_VERSION,
                  'brief': parsed.model_dump(mode='json')})


def voiceover_card(thread_id: str, brief: VoiceoverBrief, quote_id, max_eur) -> dict:
    return {
        'kind': 'plan', 'threadId': thread_id, 'title': brief.titleEs,
        'meta': {'format': 'Voz en off', 'scenes': 1, 'engineLabel': ENGINE_LABEL},
        'scenes': [{'index': 1, 'title': brief.summaryEs, 'subtitle': VOICE_LABELS[brief.voice]}],
        'items': [{'index': 1, 'title': 'Voz en off', 'state': 'enCola'}],
        'maxEur': max_eur, 'payer': 'customer_google_project', 'quoteId': quote_id,
    }


# --- Música -----------------------------------------------------------------------------------------------------
_MUSIC_OPENING = f'Compose one original instrumental music clip of about {MUSIC_CLIP_SECONDS} seconds.'
_MUSIC_LIMITS = (
    'Instrumental only: no vocals, no lyrics, no spoken words.',
    'Do not imitate or reference any real artist, band, song or copyrighted melody.',
    'Clean mix suitable as background for a product video.',
)
_MUSIC_DIRECTOR_VERSION = 'estudio-music/1'
_MUSIC_DIRECTOR_SOURCE_SHA256 = canonical_sha256({
    'director': 'estudio_music_director', 'version': _MUSIC_DIRECTOR_VERSION, 'schemaVersion': 1,
    'opening': _MUSIC_OPENING, 'limits': list(_MUSIC_LIMITS), 'clipSeconds': MUSIC_CLIP_SECONDS,
})


def _sentence(text: str) -> str:
    return text if text.endswith(('.', '!', '?')) else text + '.'


def _music_prompt(brief: MusicBrief) -> str:
    return ' '.join((
        _MUSIC_OPENING,
        f'Mood: {_sentence(brief.mood)}', f'Genre: {_sentence(brief.genre)}',
        f'Instruments: {_sentence(brief.instruments)}', f'Tempo: {_sentence(brief.tempo)}',
        f'Use: {_sentence(brief.use)}', *_MUSIC_LIMITS))


def compile_estudio_music(brief, *, project: str) -> DirectedEstudioMedia:
    """Un clip instrumental Lyria 3 de 30 s (MP3), sin entradas."""
    parsed = parse_music_brief(brief)
    if project != AUDITED_PROJECT:
        raise EstudioAudioError('El proyecto Google no coincide con la capacidad auditada.')
    prompt = _music_prompt(parsed)
    try:
        request = music_request(project, prompt)
    except ValueError as exc:
        raise EstudioAudioError('La petición de música no es válida.') from exc
    return directed_media(
        'music', director_version=_MUSIC_DIRECTOR_VERSION, director_source_sha256=_MUSIC_DIRECTOR_SOURCE_SHA256,
        brief=parsed, request=request, limits=music_limits(),
        strategy={'schemaVersion': 1, 'kind': 'estudio_music', 'directorVersion': _MUSIC_DIRECTOR_VERSION,
                  'brief': parsed.model_dump(mode='json'), 'prompt': prompt})


def music_card(thread_id: str, brief: MusicBrief, quote_id, max_eur) -> dict:
    return {
        'kind': 'plan', 'threadId': thread_id, 'title': brief.titleEs,
        'meta': {'format': 'Música', 'scenes': 1, 'durationSec': MUSIC_CLIP_SECONDS,
                 'engineLabel': ENGINE_LABEL},
        'scenes': [{'index': 1, 'title': brief.summaryEs}],
        'items': [{'index': 1, 'title': 'Música', 'state': 'enCola'}],
        'maxEur': max_eur, 'payer': 'customer_google_project', 'quoteId': quote_id,
    }


# --- Cotización -------------------------------------------------------------------------------------------------
_VOICE_CLOUD = {'error': 'cloud_not_ready', 'message': 'Conecta tu Google Cloud para crear la voz en off.'}
_VOICE_INVALID = {'error': 'brief_invalid', 'message': 'No se pudo preparar esa voz en off.'}
_MUSIC_CLOUD = {'error': 'cloud_not_ready', 'message': 'Conecta tu Google Cloud para crear la música.'}
_MUSIC_INVALID = {'error': 'brief_invalid', 'message': 'No se pudo preparar esa música.'}


def quote_estudio_voiceover(c, *, settings, user: dict, thread_id: str, brief,
                            now: datetime | None = None, issue_request_id: UUID | None = None) -> dict:
    return quote_estudio_media(
        c, settings=settings, user=user, thread_id=thread_id, brief=brief, parse=parse_voiceover_brief,
        compile_=compile_estudio_voiceover, card=voiceover_card, cloud_not_ready=_VOICE_CLOUD,
        brief_invalid=_VOICE_INVALID, now=now, issue_request_id=issue_request_id)


def quote_estudio_music(c, *, settings, user: dict, thread_id: str, brief,
                        now: datetime | None = None, issue_request_id: UUID | None = None) -> dict:
    return quote_estudio_media(
        c, settings=settings, user=user, thread_id=thread_id, brief=brief, parse=parse_music_brief,
        compile_=compile_estudio_music, card=music_card, cloud_not_ready=_MUSIC_CLOUD,
        brief_invalid=_MUSIC_INVALID, now=now, issue_request_id=issue_request_id)
