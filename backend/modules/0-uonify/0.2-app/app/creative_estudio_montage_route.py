"""Rutas del montaje del Estudio (11-12-2026): el clic «Montar» y la lectura de su estado.

POST /api/uony/estudio/montages/{id}/start   → arranca el montaje en un hilo de fondo (idempotente).
GET  /api/uony/estudio/montages/{id}         → {state, step, fileId, seconds, message}.

Mismas guardas que el preview del clip: require_origin (CSRF), require_user (dueño de SESIÓN) y la lista piloto del
Estudio. El montaje es del usuario que lo preparó; otro usuario recibe 404. Card-safe: solo el fileId de SU Drive.
"""
from __future__ import annotations

import threading
import time

from fastapi import APIRouter, HTTPException, Request

from .creative_estudio_montage_runner import execute
from .creative_estudio_montage_tool import MontageStore
from .onboarding import require_user
from .security import require_origin

# Un montaje que lleva más de esto «en marcha» se da por perdido (reinicio del servidor) y se puede volver a montar.
STALE_SECONDS = 25 * 60
_NOT_FOUND = {'error': 'montage_not_found', 'message': 'No encuentro ese montaje. Pídeselo de nuevo a Uony.'}
_PILOT = {'error': 'pilot_only', 'message': 'El montaje todavía no está disponible en tu cuenta.'}


def view(record: dict) -> dict:
    state = record.get('state', 'plan')
    if state in ('running', 'delivering') and time.time() - record.get('updatedAt', 0) > STALE_SECONDS:
        state = 'failed'
        record = {**record, 'message': 'El montaje se interrumpió. No tiene coste; pulsa «Montar» otra vez.'}
    return {'state': state, 'step': record.get('step'), 'fileId': record.get('fileId'),
            'seconds': record.get('seconds'), 'message': record.get('message')}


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
        record = store.update(montage_id, state='running', step='preparando', message=None, fileId=None)
        spawn(execute, {'database': database, 'settings': settings, 'cloud': cloud, 'drive': drive, 'store': store,
                        'owner': {'id': owner['id'], 'google_subject': owner.get('google_subject')},
                        'montage_id': montage_id})
        return view(record)

    return router
