"""Rutas del montaje del Estudio (11-12-2026): el clic «Montar» y la lectura de su estado.

POST /api/uony/estudio/montages/{id}/start   → arranca el montaje en un hilo de fondo (idempotente).
GET  /api/uony/estudio/montages/{id}         → {state, step, fileId, seconds, message, hasMedia, folderUrl}.
GET  /api/uony/estudio/montages/{id}/media   → el MP4 desde el Google Cloud del cliente (Range; ?download=1).

16-12-2026: el montaje se guarda en el bucket del cliente (montaje/<titulo>_<fecha>.mp4) y se ve al momento desde
ahí, igual que sus piezas. Los montajes antiguos siguen con su fileId de Drive.

Mismas guardas que el preview del clip: require_origin (CSRF), require_user (dueño de SESIÓN) y la lista piloto del
Estudio. El montaje es del usuario que lo preparó; otro usuario recibe 404. Card-safe: solo el fileId de SU Drive.
"""
from __future__ import annotations

import re
import threading
import time
from urllib.parse import quote

import requests
from cryptography.fernet import Fernet
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse

from .creative_clips_only_cloud_route import cloud_folder_url
from .creative_clips_only_live_provider import ClipsOnlyIdentity
from .creative_clips_only_token_provider import ClipsOnlyTokenError, clips_only_token_provider
from .google_cloud_provider import SCOPE, CloudError

from .creative_estudio_montage_runner import execute
from .creative_estudio_montage_tool import MontageStore
from .onboarding import require_user
from .security import require_origin

# Un montaje que lleva más de esto «en marcha» se da por perdido (reinicio del servidor) y se puede volver a montar.
STALE_SECONDS = 25 * 60
_NOT_FOUND = {'error': 'montage_not_found', 'message': 'No encuentro ese montaje. Pídeselo de nuevo a Uony.'}
_RANGE = re.compile(r'bytes=\d*-\d*\Z')
_CHUNK = 256 * 1024
_RECONNECT = {'error': 'cloud_not_ready', 'message': 'Vuelve a conectar tu Google Cloud para ver tu vídeo unido.'}
_PILOT = {'error': 'pilot_only', 'message': 'El montaje todavía no está disponible en tu cuenta.'}


def view(record: dict) -> dict:
    state = record.get('state', 'plan')
    if state in ('running', 'delivering') and time.time() - record.get('updatedAt', 0) > STALE_SECONDS:
        state = 'failed'
        record = {**record, 'message': 'El montaje se interrumpió. No tiene coste; pulsa «Montar» otra vez.'}
    saved = record.get('cloud') if isinstance(record.get('cloud'), dict) else None
    return {'state': state, 'step': record.get('step'), 'fileId': record.get('fileId'),
            'seconds': record.get('seconds'), 'message': record.get('message'),
            **_progress(record),
            'hasMedia': bool(saved and state == 'ready'),
            'folderUrl': cloud_folder_url(saved['bucket'], saved['name'], saved.get('project'))
            if saved and state == 'ready' else None}


def _progress(record: dict) -> dict:
    """Pieza que se prepara ahora (k de N y su tipo), solo mientras se monta."""
    progress = record.get('progress') if isinstance(record.get('progress'), dict) else {}
    return {'piece': progress.get('piece'), 'pieces': progress.get('of'), 'pieceKind': progress.get('kind')}


def _cloud_token(c, owner: dict, cipher, cloud) -> str:
    row = c.execute(
        '''SELECT google_subject,project_id,status,project_check,refresh_encrypted,scope
           FROM google_cloud_connections WHERE user_id=%s''', (str(owner['id']),)).fetchone()
    checks = row.get('project_check') if row else None
    if (not row or row['google_subject'] != owner.get('google_subject') or row['status'] != 'connected'
            or not isinstance(checks, dict) or checks.get('ready') is not True
            or SCOPE not in (row.get('scope') or '').split()):
        raise HTTPException(409, detail=_RECONNECT)
    identity = ClipsOnlyIdentity(user_id=str(owner['id']), google_subject=owner['google_subject'],
                                 project_id=row['project_id'])
    try:
        return clips_only_token_provider(connection_loader=lambda _id: dict(row), cipher=cipher, cloud=cloud)(identity)
    except (CloudError, ClipsOnlyTokenError):
        raise HTTPException(409, detail=_RECONNECT) from None


def routes(settings, database, cloud, drive, store: MontageStore | None = None, spawn=None):
    router = APIRouter(prefix='/api/uony/estudio/montages')
    store = store or MontageStore()

    def _spawn(target, kwargs):
        threading.Thread(target=target, kwargs=kwargs, name='estudio-montage', daemon=True).start()

    spawn = spawn or _spawn

    def _owned(c, request, montage_id):
        owner = require_user(c, request)
        if str(owner['id']) not in getattr(settings, 'creative_upload_pilot_user_ids', ()):
            raise HTTPException(403, detail=_PILOT)
        try:
            record = store.get(montage_id)
        except Exception:
            raise HTTPException(503, detail={'error': 'montage_unavailable',
                                             'message': 'No puedo leer el montaje ahora. Inténtalo en un momento.'})
        if not record or record.get('userId') != str(owner['id']):
            raise HTTPException(404, detail=_NOT_FOUND)
        return owner, record

    @router.get('/{montage_id}')
    def status(montage_id: str, request: Request):
        with database.connect() as c:
            _owner, record = _owned(c, request, montage_id)
        return view(record)

    @router.get('/{montage_id}/media')
    def media(montage_id: str, request: Request, download: int = 0):
        with database.connect() as c:
            owner, record = _owned(c, request, montage_id)
            saved = record.get('cloud')
            if record.get('state') != 'ready' or not isinstance(saved, dict):
                raise HTTPException(404, detail=_NOT_FOUND)
            token = _cloud_token(c, owner, Fernet(settings.encryption_key), cloud)
        url = (f'https://storage.googleapis.com/storage/v1/b/{quote(saved["bucket"], safe="")}'
               f'/o/{quote(saved["name"], safe="")}')
        headers = {'Authorization': f'Bearer {token}'}
        wanted = (request.headers.get('range') or '').strip()
        if wanted and _RANGE.fullmatch(wanted):
            headers['Range'] = wanted
        params = {'alt': 'media'}
        if saved.get('generation'):
            params['generation'] = str(saved['generation'])
        upstream = requests.get(url, params=params, headers=headers, stream=True, timeout=(10, 60))
        if upstream.status_code in (401, 403):
            upstream.close()
            raise HTTPException(409, detail=_RECONNECT)
        if upstream.status_code not in (200, 206):
            upstream.close()
            raise HTTPException(502, detail={'error': 'media_unavailable',
                                             'message': 'No se pudo leer tu vídeo unido de tu Google Cloud ahora.'})
        name = saved['name'].rsplit('/', 1)[-1]
        out = {'Content-Type': 'video/mp4', 'Accept-Ranges': 'bytes', 'Cache-Control': 'private, max-age=86400',
               'Content-Disposition': f'{"attachment" if download else "inline"}; filename="{name}"'}
        for key in ('Content-Length', 'Content-Range'):
            if upstream.headers.get(key):
                out[key] = upstream.headers[key]

        def body():
            try:
                yield from upstream.iter_content(_CHUNK)
            finally:
                upstream.close()

        return StreamingResponse(body(), status_code=upstream.status_code, headers=out)

    @router.post('/{montage_id}/start')
    def start(montage_id: str, request: Request):
        require_origin(request, settings.origin)
        with database.connect() as c:
            owner, record = _owned(c, request, montage_id)
        current = view(record)
        if current['state'] in ('running', 'delivering', 'ready'):
            return current
        if not store.claim(montage_id, STALE_SECONDS):
            return view(store.get(montage_id) or record)
        record = store.update(montage_id, state='running', step='preparando', message=None, fileId=None, cloud=None,
                              progress=None)
        spawn(execute, {'database': database, 'settings': settings, 'cloud': cloud, 'drive': drive, 'store': store,
                        'owner': {'id': owner['id'], 'google_subject': owner.get('google_subject')},
                        'montage_id': montage_id})
        return view(record)

    return router
