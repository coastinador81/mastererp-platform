"""Uony ve las fotos que el cliente adjunta con el «+» del chat (12-12-2026).

El «+» sube cada foto al Estudio (creative_owned_inputs, GCS) y añade al mensaje «Te he adjuntado N foto(s) de mi
producto.». Antes Uony solo recibía esa frase y no podía describir la foto. Aquí, en un turno escrito y solo para la
lista piloto del Estudio, se añaden al último mensaje del cliente las N fotos más recientes que subió (máx. 30 min)
como partes de imagen GCS, para que Gemini las vea. Van con su número de Estudio, el mismo que usa prepare_image.
La identidad GCS no se muestra al cliente: solo viaja a Vertex dentro de su propio proyecto.
"""
from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta, timezone

from .creative_estudio_photos import client_photos

logger = logging.getLogger(__name__)

# El texto exacto que escribe el chat (composerPhotos.ts / composerDocuments.ts).
_NOTE = re.compile(r'Te he adjuntado (\d+) fotos? de mi producto\.')
MAX_SEEN = 6
RECENT = timedelta(minutes=30)


def attached_count(text) -> int:
    match = _NOTE.search(text or '')
    return min(int(match.group(1)), MAX_SEEN) if match else 0


def _recent(uploaded_at, now) -> bool:
    if not isinstance(uploaded_at, datetime):
        return False
    if uploaded_at.tzinfo is None:
        uploaded_at = uploaded_at.replace(tzinfo=timezone.utc)
    return now - uploaded_at <= RECENT


def attach_photos(connection, user, history, photos_tool, now=None) -> int:
    """Añade al último mensaje del cliente las fotos que acaba de adjuntar. Devuelve cuántas añadió."""
    if not history or history[-1].get('role') != 'user' or not getattr(photos_tool, 'enabled', False):
        return 0
    parts = history[-1].setdefault('parts', [])
    count = attached_count(' '.join(str(part.get('text') or '') for part in parts))
    if not count:
        return 0
    now = now or datetime.now(timezone.utc)
    chosen = [photo for photo in client_photos(connection, user)[-count:] if _recent(photo.uploaded_at, now)]
    if not chosen:
        logger.warning('Uony photo note without recent photos user_id=%s', user['id'])
        return 0
    numbers = ', '.join(f'nº {photo.number}' for photo in chosen)
    parts.append({'text': (
        f'[Fotos adjuntas en este mensaje, en orden: {numbers} del Estudio. Míralas tú mismo para describirlas o '
        'comentarlas; para crear una imagen con ellas, pasa esos números en referencePhotos de prepare_image.]')})
    for photo in chosen:
        parts.append({'fileData': {'fileUri': photo.reference.uri, 'mimeType': photo.reference.mime_type}})
    logger.info('Uony sees attached photos user_id=%s count=%s', user['id'], len(chosen))
    return len(chosen)
