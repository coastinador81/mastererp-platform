"""Límites de una pieza SÍNCRONA del Estudio (imagen, voz en off, música) para el binding y el worker.

Entran en el `limitsSha256` del binding al cotizar; el worker los relee del snapshot persistido de la cotización y
los cruza con el cuerpo de la petición antes del POST (mismo papel que `ClipLimits` para el clip de 8 s/720p).
PURO, sin red ni BD. Fail-closed fuera del allowset.
"""
from __future__ import annotations

from dataclasses import dataclass

from .creative_clips_only_binding import ClipsOnlyBindingError
from .creative_image_contracts import VERIFIED_IMAGE_SIZE

# Proporciones que ofrece Uony: las habituales de producto, redes y Amazon (todas verificadas en Vertex).
IMAGE_ASPECTS = ('1:1', '4:5', '3:4', '4:3', '16:9', '9:16')
# Voces Chirp 3 HD en español de España que ofrece Uony (dos de mujer y dos de hombre).
VOICES = ('Kore', 'Aoede', 'Charon', 'Puck')
# Tope del texto de una voz en off: el de una petición de Cloud TTS (5.000 bytes UTF-8).
VOICE_MAX_BYTES = 5000
# Lyria 3 Clip: un clip instrumental de 30 s por petición.
MUSIC_CLIP_SECONDS = 30


@dataclass(frozen=True)
class MediaLimits:
    """`kind` image | voice | music. `detail`: la proporción (imagen) o la voz (voz en off)."""
    kind: str
    detail: str | None = None

    @property
    def aspect_ratio(self) -> str | None:
        return self.detail if self.kind == 'image' else None

    def payload(self) -> dict:
        if self.kind == 'image':
            return {'schemaVersion': 1, 'kind': 'image', 'outputs': 1, 'aspectRatio': self.detail,
                    'imageSize': VERIFIED_IMAGE_SIZE}
        if self.kind == 'voice':
            return {'schemaVersion': 1, 'kind': 'voice', 'outputs': 1, 'voice': self.detail,
                    'maxTextBytes': VOICE_MAX_BYTES, 'audioEncoding': 'MP3'}
        return {'schemaVersion': 1, 'kind': 'music', 'outputs': 1, 'clipSeconds': MUSIC_CLIP_SECONDS}


def image_limits(aspect_ratio: str) -> MediaLimits:
    if aspect_ratio not in IMAGE_ASPECTS:
        raise ClipsOnlyBindingError('La proporción de la imagen no está permitida.')
    return MediaLimits('image', aspect_ratio)


def voice_limits(voice: str) -> MediaLimits:
    if voice not in VOICES:
        raise ClipsOnlyBindingError('La voz no está permitida.')
    return MediaLimits('voice', voice)


def music_limits() -> MediaLimits:
    return MediaLimits('music')


def valid_media_limits(limits) -> bool:
    if not isinstance(limits, MediaLimits):
        return False
    try:
        rebuilt = {'image': lambda: image_limits(limits.detail), 'voice': lambda: voice_limits(limits.detail),
                   'music': music_limits}[limits.kind]()
    except (KeyError, ClipsOnlyBindingError):
        return False
    return rebuilt == limits


def media_limits_from_snapshot(snapshot) -> MediaLimits:
    """Reconstruye los límites persistidos (lectura del worker). Fail-closed fuera del allowset."""
    if not isinstance(snapshot, dict) or snapshot.get('outputs') != 1:
        raise ClipsOnlyBindingError('Los límites persistidos no son de una pieza.')
    kind = snapshot.get('kind')
    if kind == 'image':
        limits = image_limits(snapshot.get('aspectRatio'))
    elif kind == 'voice':
        limits = voice_limits(snapshot.get('voice'))
    elif kind == 'music':
        limits = music_limits()
    else:
        raise ClipsOnlyBindingError('Los límites persistidos no son de una pieza.')
    if snapshot != limits.payload():
        raise ClipsOnlyBindingError('Los límites persistidos no son admisibles.')
    return limits


def assert_image_body_matches_limits(body, limits: MediaLimits) -> None:
    """El cuerpo generateContent refleja EXACTAMENTE la proporción y el tamaño aprobados. ValueError si no."""
    config = body.get('generationConfig') if isinstance(body, dict) else None
    image = config.get('imageConfig') if isinstance(config, dict) else None
    if (not isinstance(limits, MediaLimits) or limits.kind != 'image' or not isinstance(image, dict)
            or image.get('aspectRatio') != limits.detail
            or image.get('imageSize') != VERIFIED_IMAGE_SIZE):
        raise ValueError('El cuerpo de la imagen no coincide con los límites aprobados.')


def assert_body_matches_media_limits(request, limits: MediaLimits) -> None:
    """Cuerpo ↔ límites aprobados para cualquier pieza síncrona. ValueError si no casan."""
    from .creative_cloud_tts_contracts import CloudTtsRequest
    from .creative_image_contracts import ImageRequest
    from .creative_music_contracts import MusicRequest
    if isinstance(request, ImageRequest):
        assert_image_body_matches_limits(request.body, limits)
        return
    if isinstance(request, CloudTtsRequest):
        text = (request.body.get('input') or {}).get('text') if isinstance(request.body, dict) else None
        if (not isinstance(limits, MediaLimits) or limits.kind != 'voice' or not isinstance(text, str)
                or len(text.encode('utf-8')) > VOICE_MAX_BYTES
                or request.body.get('voice') != {'languageCode': 'es-ES',
                                                 'name': f'es-ES-Chirp3-HD-{limits.detail}'}
                or request.body.get('audioConfig') != {'audioEncoding': 'MP3'}):
            raise ValueError('El cuerpo de la voz no coincide con los límites aprobados.')
        return
    if isinstance(request, MusicRequest):
        body = request.body if isinstance(request.body, dict) else {}
        if (not isinstance(limits, MediaLimits) or limits.kind != 'music' or body.get('store') is not False
                or body.get('model') != request.model or request.input_manifest):
            raise ValueError('El cuerpo de la música no coincide con los límites aprobados.')
        return
    raise ValueError('La petición no es una pieza síncrona.')
