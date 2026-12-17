"""Estudio · Uony avisa en la conversación cuando une un proyecto (dueño, 16-12-2026).

Al pulsar «Unir» en la pantalla del proyecto, Uony dice en la conversación abierta «Estoy uniendo tus escenas…» y,
al terminar, deja allí el vídeo unido. No es una respuesta del modelo (no gasta nada): es un aviso guardado en la
tabla runtime creative_estudio_chat_notes, que GET /api/uony/threads mezcla en el hilo como mensaje de Uony con
`estudioMontage` (la pantalla lo pinta con los pasos reales del montaje y, al acabar, el reproductor).
"""
from __future__ import annotations

import logging
from uuid import UUID

from psycopg.types.json import Jsonb

logger = logging.getLogger(__name__)

SCHEMA = '''CREATE TABLE IF NOT EXISTS creative_estudio_chat_notes(
    user_id uuid NOT NULL, montage_id uuid NOT NULL, thread_id text NOT NULL, title text NOT NULL,
    scenes jsonb NOT NULL DEFAULT '[]'::jsonb, with_audio boolean NOT NULL DEFAULT false,
    state text NOT NULL DEFAULT 'running', created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, montage_id))'''
_ready: set[str] = set()
_STATES = ('running', 'ready', 'failed')
CLIP_PREFIX = 'estudio-clip:'


def ensure_schema(database) -> None:
    key = repr(sorted((getattr(database, 'config', None) or {}).items()))
    if key in _ready:
        return
    with database.connect() as c:
        c.execute('SELECT pg_advisory_xact_lock(71072161)')
        c.execute(SCHEMA)
    _ready.add(key)


def _chat_thread(c, user: dict, thread_id) -> str | None:
    if not isinstance(thread_id, str) or not thread_id or len(thread_id) > 120:
        return None
    thread_id = thread_id.removeprefix(CLIP_PREFIX)
    row = c.execute('SELECT id FROM uony_threads WHERE user_id=%s AND id=%s AND deleted_at IS NULL',
                    (user['id'], thread_id)).fetchone()
    return row['id'] if row else None


def scenes_of(detail: dict, pieces: list[dict]) -> list[dict]:
    """Las escenas del vídeo unido, en orden, con su pieza (para la miniatura) y su título."""
    titles = {scene['position']: scene['title'] for scene in detail.get('scenes') or []}
    return [{'title': str(titles.get(piece['order']) or f"Escena {piece['order']}")[:160],
             'kind': 'image' if piece['kind'] == 'image' else 'video', 'jobId': str(piece['jobId'])}
            for piece in pieces if piece['kind'] in ('video', 'image')][:12]


def record(c, user: dict, *, montage_id: str, threads: list, title: str, scenes: list[dict],
           with_audio: bool) -> str | None:
    """Apunta el aviso en la primera conversación válida (la abierta; si no, la del proyecto). Sin una, no hace nada."""
    thread = next((t for t in (_chat_thread(c, user, value) for value in threads) if t), None)
    if thread is None:
        return None
    c.execute('''INSERT INTO creative_estudio_chat_notes(user_id,montage_id,thread_id,title,scenes,with_audio)
        VALUES(%s,%s,%s,%s,%s,%s) ON CONFLICT (user_id,montage_id) DO NOTHING''',
              (user['id'], UUID(montage_id), thread, title[:160], Jsonb(scenes), bool(with_audio)))
    return thread


def settle(database, owner: dict, montage_id: str, state: str) -> None:
    """El montaje terminó: el aviso pasa a «unido» o «no se pudo». Nunca lanza (lo llama el hilo de fondo)."""
    if state not in _STATES:
        return
    try:
        with database.connect() as c:
            if c.execute("SELECT to_regclass('creative_estudio_chat_notes') AS t").fetchone()['t'] is None:
                return
            c.execute('UPDATE creative_estudio_chat_notes SET state=%s WHERE user_id=%s AND montage_id=%s',
                      (state, owner['id'], UUID(montage_id)))
    except Exception as error:  # noqa: BLE001 - el aviso no puede tumbar el montaje
        logger.warning('montage note settle error_class=%s', type(error).__name__)


def text_of(title: str, state: str) -> str:
    if state == 'ready':
        return f'Ya he unido las escenas de «{title}». Aquí tienes el vídeo.'
    if state == 'failed':
        return f'No he podido unir las escenas de «{title}» esta vez. No tiene coste; puedes volver a intentarlo.'
    return f'Estoy uniendo tus escenas de «{title}». Te dejo aquí el vídeo en cuanto esté.'


def history(c, user: dict) -> list[tuple]:
    """(thread_id, created_at, mensaje de Uony) de los últimos avisos, para mezclarlos en GET /threads."""
    if c.execute("SELECT to_regclass('creative_estudio_chat_notes') AS t").fetchone()['t'] is None:
        return []
    rows = c.execute('''SELECT n.montage_id,n.thread_id,n.title,n.scenes,n.with_audio,n.state,n.created_at
        FROM creative_estudio_chat_notes n JOIN uony_threads t ON t.user_id=n.user_id AND t.id=n.thread_id
        WHERE n.user_id=%s AND t.deleted_at IS NULL ORDER BY n.created_at DESC LIMIT 50''',
                     (user['id'],)).fetchall()
    return [(row['thread_id'], row['created_at'], {
        'role': 'assistant', 'text': text_of(row['title'], row['state']), 'model': 'uonify-montage',
        'estudioMontage': {'montageId': str(row['montage_id']), 'title': row['title'],
                           'scenes': row['scenes'] or [], 'withAudio': row['with_audio']}})
        for row in rows]
