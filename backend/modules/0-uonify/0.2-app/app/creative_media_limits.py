"""Límites de una pieza de medios síncrona del Estudio (hoy, una imagen) para el binding y el worker.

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


@dataclass(frozen=True)
class MediaLimits:
    """Para la imagen: 1 imagen, 1K y su proporción."""
    kind: str
    aspect_ratio: str
    image_size: str = VERIFIED_IMAGE_SIZE

    def payload(self) -> dict:
        return {'schemaVersion': 1, 'kind': self.kind, 'outputs': 1, 'aspectRatio': self.aspect_ratio,
                'imageSize': self.image_size}


def image_limits(aspect_ratio: str) -> MediaLimits:
    if aspect_ratio not in IMAGE_ASPECTS:
        raise ClipsOnlyBindingError('La proporción de la imagen no está permitida.')
    return MediaLimits('image', aspect_ratio)


def media_limits_from_snapshot(snapshot) -> MediaLimits:
    """Reconstruye los límites persistidos (lectura del worker). Fail-closed fuera del allowset."""
    if not isinstance(snapshot, dict) or snapshot.get('kind') != 'image' or snapshot.get('outputs') != 1:
        raise ClipsOnlyBindingError('Los límites persistidos no son de una imagen.')
    limits = image_limits(snapshot.get('aspectRatio'))
    if snapshot != limits.payload():
        raise ClipsOnlyBindingError('Los límites persistidos no son admisibles.')
    return limits


def assert_image_body_matches_limits(body, limits: MediaLimits) -> None:
    """El cuerpo generateContent refleja EXACTAMENTE la proporción y el tamaño aprobados. ValueError si no."""
    config = body.get('generationConfig') if isinstance(body, dict) else None
    image = config.get('imageConfig') if isinstance(config, dict) else None
    if (not isinstance(limits, MediaLimits) or limits.kind != 'image' or not isinstance(image, dict)
            or image.get('aspectRatio') != limits.aspect_ratio
            or image.get('imageSize') != limits.image_size):
        raise ValueError('El cuerpo de la imagen no coincide con los límites aprobados.')
