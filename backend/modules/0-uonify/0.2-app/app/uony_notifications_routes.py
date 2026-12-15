"""Campana de avisos (boceto v3 de Estudio, 11-12-2026): avisa cuando una pieza de Estudio termina.

Contrato de la campana de la web (modules/notifications/api/notifications.ts):
  GET  /api/notifications?limit=50   → {items: [{id,type,title,body,createdAt,readAt,href}], unread}
  POST /api/notifications/{id}/read  → {id, readAt, unread}
  POST /api/notifications/read-all   → {updated, readAt, unread: 0}

Los avisos no se guardan: se leen del estado real de las piezas (quote_job_status, solo lectura) de los últimos días,
así que no hay nada que pueda quedar desincronizado. Solo se guarda qué avisos leyó la persona y desde cuándo usa la
campana: lo que ya había terminado antes de su primera visita llega leído, para no estrenarla con avisos viejos.
Una pieza que se está creando no avisa (se ve en la tarjeta «Creando» de la Biblioteca); una borrada, tampoco.
Sesión del dueño (require_user); los POST exigen el origen de Uonify. Card-safe: sin ids internos ni costes.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException, Request

from .creative_clips_only_clip_status import quote_job_status
from .onboarding import require_user
from .security import require_origin

WINDOW = timedelta(days=14)
_MAX = 50
_DDL = (
    '''CREATE TABLE IF NOT EXISTS uony_notification_reads(
        user_id uuid NOT NULL, notification_id text NOT NULL, read_at timestamptz NOT NULL DEFAULT now(),
        PRIMARY KEY (user_id, notification_id))''',
    '''CREATE TABLE IF NOT EXISTS uony_notification_since(
        user_id uuid PRIMARY KEY, since timestamptz NOT NULL DEFAULT now())''',
    '''CREATE TABLE IF NOT EXISTS creative_estudio_hidden_pieces(
        user_id uuid NOT NULL, quote_id uuid NOT NULL, hidden_at timestamptz NOT NULL DEFAULT now(),
        PRIMARY KEY (user_id, quote_id))''',
)
_KINDS = {
    'image_generation': ('imagen', 'f'), 'voiceover_generation': ('voz en off', 'f'),
    'music_generation': ('música', 'f'),
}
_NOT_FOUND = {'error': 'not_found', 'message': 'Ese aviso ya no existe.'}


def _kind(snapshot) -> tuple[str, str]:
    operations = ((snapshot or {}).get('execution') or {}).get('requestOperations') or []
    kind = operations[0].get('kind') if operations and isinstance(operations[0], dict) else None
    return _KINDS.get(kind, ('vídeo', 'm'))


def _message(status: str, snapshot) -> tuple[str, str, str] | None:
    """(tipo, título, texto) del aviso de una pieza, o None si su estado no avisa."""
    noun, gender = _kind(snapshot)
    tu = f'Tu {noun}'
    done = 'lista' if gender == 'f' else 'listo'
    it = 'la' if gender == 'f' else 'lo'  # «Tu vídeo está listo. Ábrelo…» (12-12-2026: decía «Ábrela» también al vídeo)
    if status == 'ready':
        return 'video_ready', f'{tu} está {done}', f'Ábre{it} en tu Biblioteca de Estudio.'
    if status == 'generated_delivery_failed':
        return 'announcement', f'{tu} no se pudo guardar', f'Ábre{it} en Estudio y pulsa «Comprobar de nuevo».'
    if status == 'stalled':
        return 'announcement', f'{tu} no terminó', f'Puedes borrar{it} en Estudio y pedírse{it} de nuevo a Uony.'
    if status in ('failed', 'google_no_video'):
        return 'announcement', f'{tu} no se pudo crear', 'Cuéntale a Uony otra versión cuando quieras.'
    return None


def _iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat().replace('+00:00', 'Z')


def routes(settings, database):
    router = APIRouter(prefix='/api/notifications')
    ready = {'tables': False}

    def _tables(c):
        if not ready['tables']:
            for ddl in _DDL:
                c.execute(ddl)
            ready['tables'] = True

    def _since(c, user_id: str, now: datetime) -> datetime:
        c.execute('''INSERT INTO uony_notification_since(user_id, since) VALUES (%s,%s)
                     ON CONFLICT (user_id) DO NOTHING''', (user_id, now))
        row = c.execute('SELECT since FROM uony_notification_since WHERE user_id=%s', (user_id,)).fetchone()
        return row['since'] if row else now

    def _items(c, user, now: datetime) -> list[dict]:
        user_id = str(user['id'])
        _tables(c)
        since = _since(c, user_id, now)
        rows = c.execute(
            '''SELECT q.id, q.expires_at, q.quote_snapshot, j.created_at
               FROM creative_execution_quotes q
               JOIN creative_execution_approvals a ON a.user_id=q.user_id AND a.quote_id=q.id
               JOIN creative_execution_jobs j ON j.user_id=a.user_id AND j.approval_id=a.id
               WHERE q.user_id=%s AND j.created_at > %s
                 AND q.thread_id LIKE 'estudio-clip:%%'
                 AND NOT EXISTS (SELECT 1 FROM creative_estudio_hidden_pieces h
                                 WHERE h.user_id=q.user_id AND h.quote_id=q.id)
               ORDER BY j.created_at DESC LIMIT %s''',
            (user_id, now - WINDOW, _MAX)).fetchall()
        reads = {r['notification_id']: r['read_at'] for r in c.execute(
            'SELECT notification_id, read_at FROM uony_notification_reads WHERE user_id=%s', (user_id,)).fetchall()}
        items = []
        for row in rows:
            status = quote_job_status(c, user, row, now)['status']
            message = _message(status, row['quote_snapshot'])
            if not message:
                continue
            kind, title, body = message
            nid = f'estudio:{row["id"]}:{status}'
            created = row['created_at']
            read_at = reads.get(nid) or (since if created < since else None)
            items.append({'id': nid, 'type': kind, 'title': title, 'body': body, 'createdAt': _iso(created),
                          'readAt': _iso(read_at) if read_at else None, 'href': '/espacio/estudio'})
        return items

    @router.get('')
    def list_notifications(request: Request, limit: int = _MAX):
        now = datetime.now(timezone.utc)
        with database.connect() as c:
            user = require_user(c, request)
            items = _items(c, user, now)
        unread = sum(1 for item in items if not item['readAt'])
        return {'items': items[:max(1, min(limit, _MAX))], 'unread': unread}

    @router.post('/read-all')
    def read_all(request: Request):
        require_origin(request, settings.origin)
        now = datetime.now(timezone.utc)
        with database.connect() as c:
            user = require_user(c, request)
            pending = [item['id'] for item in _items(c, user, now) if not item['readAt']]
            for nid in pending:
                c.execute('''INSERT INTO uony_notification_reads(user_id, notification_id, read_at)
                             VALUES (%s,%s,%s) ON CONFLICT DO NOTHING''', (str(user['id']), nid, now))
        return {'updated': len(pending), 'readAt': _iso(now), 'unread': 0}

    @router.post('/{notification_id}/read')
    def read_one(notification_id: str, request: Request):
        require_origin(request, settings.origin)
        now = datetime.now(timezone.utc)
        with database.connect() as c:
            user = require_user(c, request)
            items = _items(c, user, now)
            if notification_id not in {item['id'] for item in items}:
                raise HTTPException(404, detail=_NOT_FOUND)
            c.execute('''INSERT INTO uony_notification_reads(user_id, notification_id, read_at)
                         VALUES (%s,%s,%s) ON CONFLICT DO NOTHING''', (str(user['id']), notification_id, now))
            unread = sum(1 for item in items if not item['readAt'] and item['id'] != notification_id)
        return {'id': notification_id, 'readAt': _iso(now), 'unread': unread}

    return router
