"""Estudio · paso 7 del boceto v3 (15-12-2026): Alargar, Recortar, Unir y Voz y música sobre un proyecto.

Todo se hace con el montaje de Uonify (la Lambda del motor de montaje), sin IA de pago: editar no gasta nada del
cliente (método de la dueña). Lo único que cuesta es crear cada plano, y eso sigue siendo su «Crear» en el chat.

- Alargar: una pieza LISTA de la Biblioteca (vídeo o imagen) entra como escena nueva al final del proyecto, como su
  versión elegida. Así se encadenan planos ya creados.
- Recortar: el tramo de cada escena se guarda en la escena (trim_in_ms/trim_out_ms, ver creative_estudio_projects);
  aquí solo se aplica al montar.
- Voz y música: una voz en off y una música LISTAS de la Biblioteca, como mucho una de cada, debajo de todo el vídeo.
- Unir: las escenas en su orden (la versión elegida: el vídeo y, si no hay, la imagen), recortadas, con la voz y la
  música → un montaje nuevo en MontageStore. Lo arranca la ruta del montaje de siempre (POST /montages/{id}/start).

CARD-SAFE: al navegador solo van ids propios del cliente y textos; nunca rutas ni hashes.
"""
from __future__ import annotations

import time
from datetime import datetime, timezone
from uuid import UUID, uuid4

from . import creative_estudio_chat_notes as chat_notes
from .creative_clips_only_clip_status import quote_job_status
from .creative_clips_only_drive_delivery_store import (ClipsOnlyDriveDeliveryStoreError,
                                                       clips_only_resolve_adopted_clip)
from .creative_estudio_montage_tool import _MIMES, _USABLE, _piece_kind
from .creative_estudio_projects import (ProjectError, _project_row, _touch, add_scene, clean_text, link_piece,
                                        project_detail)

_PROJECT_KIND = {'video': 'video', 'image': 'imagen'}
_AUDIO = {'voice': ('voice_quote_id', 'voz en off'), 'music': ('music_quote_id', 'música')}


def _quote(c, user_id: str, quote_id):
    try:
        key = UUID(str(quote_id))
    except (ValueError, TypeError, AttributeError):
        raise ProjectError(404, 'piece_not_found', 'Esa pieza no existe.') from None
    row = c.execute('''SELECT id, expires_at, quote_snapshot, thread_id FROM creative_execution_quotes
        WHERE user_id=%s AND id=%s''', (user_id, key)).fetchone()
    if not row:
        raise ProjectError(404, 'piece_not_found', 'Esa pieza no existe.')
    return row


def ready_piece(c, user: dict, quote_id, now: datetime | None = None) -> dict:
    """Una pieza del cliente, LISTA y adoptada: {quoteId, kind (video|image|voice|music), jobId}. Fail-closed."""
    user_id = str(user['id'])
    row = _quote(c, user_id, quote_id)
    status = quote_job_status(c, user, row, now or datetime.now(timezone.utc))
    if status.get('status') not in _USABLE or not status.get('jobId'):
        raise ProjectError(409, 'piece_not_ready', 'Esa pieza todavía no está lista.')
    kind = _piece_kind(row['quote_snapshot'])
    try:
        adopted = clips_only_resolve_adopted_clip(c, user_id=user_id, job_id=str(status['jobId']))
    except ClipsOnlyDriveDeliveryStoreError:
        raise ProjectError(409, 'piece_not_ready', 'Esa pieza no está disponible ahora.') from None
    if adopted.receipt.mime_type not in _MIMES[kind]:
        raise ProjectError(422, 'piece_invalid', 'Esa pieza no se puede usar aquí.')
    return {'quoteId': str(row['id']), 'kind': kind, 'jobId': str(status['jobId'])}


def extend_with_piece(c, user: dict, project_id, body: dict) -> UUID:
    """Alargar: la pieza (vídeo o imagen lista) entra como escena nueva al final, ya elegida."""
    user_id = str(user['id'])
    project = _project_row(c, user_id, project_id)
    piece = ready_piece(c, user, body.get('quoteId'))
    if piece['kind'] not in _PROJECT_KIND:
        raise ProjectError(422, 'piece_invalid', 'Para alargar elige un vídeo o una imagen.')
    title = clean_text(body.get('title'), 80, 'el título de la escena', required=False) or 'Plano añadido'
    scene_id = add_scene(c, user_id, project['id'], {'title': title})
    link_piece(c, user_id, scene_id, piece['quoteId'], _PROJECT_KIND[piece['kind']])
    return scene_id


def set_audio(c, user: dict, project_id, body: dict) -> None:
    """Voz y música: {"voiceQuoteId": id|null, "musicQuoteId": id|null}; solo cambia lo que llega."""
    user_id = str(user['id'])
    project = _project_row(c, user_id, project_id)
    changes = {}
    for kind, (column, label) in _AUDIO.items():
        field = f'{kind}QuoteId'
        if field not in body:
            continue
        value = body[field]
        if value is None:
            changes[column] = None
            continue
        piece = ready_piece(c, user, value)
        if piece['kind'] != kind:
            raise ProjectError(422, 'piece_invalid', f'Esa pieza no es una {label}.')
        changes[column] = UUID(piece['quoteId'])
    if not changes:
        return
    sets = ', '.join(f'{column}=%s' for column in changes)
    c.execute(f'UPDATE creative_estudio_projects SET {sets}, updated_at=now() WHERE user_id=%s AND id=%s',
              (*changes.values(), user_id, project['id']))


def montage_pieces(c, user: dict, project_id) -> tuple[dict, list[dict]]:
    """Unir: las piezas del montaje del proyecto, en orden, con su recorte. Exige todas las escenas listas."""
    now = datetime.now(timezone.utc)
    detail = project_detail(c, user, project_id, now)
    if not detail['scenes']:
        raise ProjectError(409, 'project_empty', 'El proyecto aún no tiene escenas.')
    pieces = []
    for scene in detail['scenes']:
        versions = scene['versions']
        video = next((v for v in versions if v['kind'] == 'video' and v['chosen'] and v['state'] == 'lista'), None)
        image = next((v for v in versions if v['kind'] == 'imagen' and v['chosen'] and v['state'] == 'lista'), None)
        current = video or image
        if current is None:
            raise ProjectError(409, 'scene_not_ready',
                               f"La escena {scene['position']} («{scene['title']}») aún no tiene su vídeo o su "
                               'imagen lista.')
        piece = ready_piece(c, user, current['quoteId'], now)
        entry = {'order': scene['position'], 'kind': piece['kind'], 'jobId': piece['jobId']}
        trim = scene.get('trim')
        if trim and piece['kind'] == 'video':
            entry['trim'] = [trim['inSec'], trim['outSec']]
        pieces.append(entry)
    for kind in _AUDIO:
        quote_id = detail.get(f'{kind}QuoteId')
        if quote_id:
            piece = ready_piece(c, user, quote_id, now)
            pieces.append({'order': len(pieces) + 1, 'kind': piece['kind'], 'jobId': piece['jobId']})
    if len([p for p in pieces if p['kind'] in ('video', 'image')]) > 12 or len(pieces) > 12:
        raise ProjectError(409, 'project_too_long', 'Por ahora se unen como mucho 12 piezas a la vez.')
    return detail, pieces


def prepare_project_montage(c, user: dict, project_id, store, chat_thread=None) -> str:
    """Guarda el montaje del proyecto (estado «plan») y lo apunta en el proyecto. Devuelve su id. Con la conversación
    abierta (o, si no vale, la del proyecto), Uony avisa allí de que está uniendo (creative_estudio_chat_notes)."""
    detail, pieces = montage_pieces(c, user, project_id)
    montage_id = str(uuid4())
    store.put({'id': montage_id, 'userId': str(user['id']), 'threadId': detail['threadId'],
               'projectId': detail['id'], 'title': detail['title'], 'pieces': pieces, 'state': 'plan',
               'createdAt': time.time(), 'updatedAt': time.time()})
    c.execute('UPDATE creative_estudio_projects SET montage_id=%s WHERE user_id=%s AND id=%s',
              (UUID(montage_id), str(user['id']), UUID(detail['id'])))
    _touch(c, str(user['id']), UUID(detail['id']))
    chat_notes.record(c, user, montage_id=montage_id, threads=[chat_thread, detail.get('threadId')],
                      title=detail['title'], scenes=chat_notes.scenes_of(detail, pieces),
                      with_audio=any(p['kind'] in _AUDIO for p in pieces))
    return montage_id
