"""Uony ve las fotos que el cliente adjunta con el «+» del chat (12-12-2026).

El «+» sube cada foto al Estudio (creative_owned_inputs, GCS) y manda con el mensaje sus ids opacos (photoIds).
Antes Uony solo recibía la frase «Te he adjuntado N foto(s)» y no podía describirlas. Aquí, en un turno escrito
y solo para la lista piloto del Estudio, esas fotos (propias, de imagen y vigentes) se añaden al último mensaje del
cliente como partes de imagen GCS, para que Gemini las vea, con su número de Estudio (el de prepare_image).
Va por id y no por fecha: re-subir una foto ya subida no crea fila nueva (dedupe por contenido) y devuelve el id
existente. La identidad GCS no se muestra al cliente: solo viaja a Vertex dentro de su propio proyecto.
"""
from __future__ import annotations

import logging

from .creative_estudio_photos import client_photos, mark_photos_seen

logger = logging.getLogger(__name__)

MAX_SEEN = 6


def _owned_images(connection, user, ids):
    rows = connection.execute(
        """SELECT id, mime_type, storage_bucket, storage_name FROM creative_owned_inputs
            WHERE user_id=%s AND id = ANY(%s) AND kind='image' AND authorization_state='allowed'""",
        (str(user['id']), ids)).fetchall()
    by_id = {str(row['id']): row for row in rows}
    return [by_id[i] for i in ids if i in by_id]


def attach_photos(connection, user, history, photos_tool, photo_ids) -> int:
    """Añade al último mensaje del cliente las fotos que adjuntó. Devuelve cuántas añadió."""
    ids = list(dict.fromkeys(str(i) for i in (photo_ids or ())))[:MAX_SEEN]
    if (not ids or not history or history[-1].get('role') != 'user'
            or not getattr(photos_tool, 'enabled', False)):
        return 0
    rows = _owned_images(connection, user, ids)
    if not rows:
        logger.warning('Uony photo ids without owned images user_id=%s count=%s', user['id'], len(ids))
        return 0
    try:  # 12-12: la foto vuelta a adjuntar cuenta como reciente y tiene número (si no, «sin número»).
        with connection.transaction():  # savepoint: si falla, la transacción del turno sigue sana
            mark_photos_seen(connection, user, [row['id'] for row in rows])
    except Exception:  # Sin poder apuntarlo, la foto se ve igual; solo puede quedar sin número.
        logger.warning('Uony photo seen not saved user_id=%s', user['id'])
    numbers = {photo.asset_id: photo.number for photo in client_photos(connection, user)}
    labels = [f"nº {numbers[str(row['id'])]}" if str(row['id']) in numbers else 'sin número' for row in rows]
    parts = history[-1].setdefault('parts', [])
    parts.append({'text': (
        f"[Fotos adjuntas en este mensaje, en orden: {', '.join(labels)} del Estudio. Míralas tú mismo para "
        'describirlas o comentarlas; para crear una imagen con ellas, pasa sus números en referencePhotos de '
        'prepare_image.]')})
    for row in rows:
        parts.append({'fileData': {'fileUri': f"gs://{row['storage_bucket']}/{row['storage_name']}",
                                   'mimeType': row['mime_type']}})
    logger.info('Uony sees attached photos user_id=%s count=%s', user['id'], len(rows))
    return len(rows)
