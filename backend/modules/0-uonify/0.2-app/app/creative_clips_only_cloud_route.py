"""La pieza del Estudio se ve y se descarga desde el Google Cloud del PROPIO cliente (decisión del dueño, 11-12-2026).

Antes la tarjeta esperaba a copiar la pieza a Drive para enseñarla, y eso tardaba. Ahora:
  * GET /clips/{job_id}/cloud: dice si la pieza ya está en el bucket del cliente, su tipo, la carpeta de su consola
    de Cloud («Abrir carpeta en Cloud») y, si el cliente ya la guardó en Drive, su fileId.
  * GET /clips/{job_id}/media: sirve los bytes del bucket del cliente (con Range, para que el vídeo avance y se
    pueda saltar) leídos con SU conexión de Cloud. Con ?download=1 se descarga como archivo.
Drive pasa a ser opcional: «Guardar en Drive» sigue usando POST /clips/{job_id}/preview.

Seguridad: sesión del dueño (require_user, nunca del cuerpo); solo la pieza adoptada y vigente de SU trabajo
(clips_only_resolve_adopted_clip); se lee de SU bucket con SU token. El bucket es suyo: enseñarle su carpeta es
lo que pidió. Sin lock de base de datos durante la red.
"""
from __future__ import annotations

import logging
import re
import threading
import time
from urllib.parse import quote

import requests
from cryptography.fernet import Fernet
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse

from .creative_clips_only_drive_delivery import DELIVERABLE_MIMES
from .creative_clips_only_drive_delivery_store import (
    ClipsOnlyDriveDeliveryStoreError, clips_only_get_delivery,
    clips_only_resolve_adopted_clip)
from .creative_clips_only_live_provider import ClipsOnlyIdentity
from .creative_clips_only_token_provider import (ClipsOnlyTokenError,
                                                 clips_only_token_provider)
from .creative_estudio_cloud_files import ensure_organized_copy
from .google_cloud_provider import SCOPE, CloudError
from .onboarding import require_user

_RANGE = re.compile(r'bytes=\d*-\d*\Z')
_CHUNK = 256 * 1024
_TOKEN_TTL_SECONDS = 40 * 60
_LOG = logging.getLogger(__name__)
_EXTRA_MIMES = {'audio/wav': 'wav', 'audio/x-wav': 'wav', 'audio/mp4': 'm4a', 'image/webp': 'webp'}


def media_file_name(job_id: str, mime_type: str) -> str:
    """Nombre sencillo del archivo que descarga el cliente."""
    safe = re.sub(r'[^A-Za-z0-9_-]', '', str(job_id))[:12] or 'estudio'
    ext = DELIVERABLE_MIMES.get(mime_type) or _EXTRA_MIMES.get(mime_type) or 'bin'
    kind = ('video' if mime_type.startswith('video/') else
            'imagen' if mime_type.startswith('image/') else 'audio')
    return f'uonify-{kind}-{safe}.{ext}'


def _clean_title(title: str | None) -> str | None:
    return title.strip()[:120] if isinstance(title, str) and title.strip() else None


def cloud_folder_url(bucket: str, name: str, project_id: str | None) -> str:
    """Carpeta del objeto en la consola de Google Cloud del cliente (su proyecto, su bucket)."""
    folder = name.rsplit('/', 1)[0] if '/' in name else ''
    path = quote(f'{bucket}/{folder}'.rstrip('/'), safe='/-_.')
    url = f'https://console.cloud.google.com/storage/browser/{path}'
    return f'{url}?project={quote(project_id, safe="-_.")}' if project_id else url


def routes(settings, database, cloud):
    router = APIRouter(prefix='/api/uony/estudio')
    cipher = Fernet(settings.encryption_key)
    tokens: dict[str, tuple[float, str]] = {}
    lock = threading.Lock()

    def _cloud_row(c, owner):
        row = c.execute(
            '''SELECT google_subject,project_id,status,project_check,refresh_encrypted,scope
               FROM google_cloud_connections WHERE user_id=%s''',
            (owner['id'],)).fetchone()
        checks = row.get('project_check') if row else None
        if (not row or row['google_subject'] != owner.get('google_subject')
                or row['status'] != 'connected' or not isinstance(checks, dict)
                or checks.get('ready') is not True
                or SCOPE not in (row.get('scope') or '').split()):
            raise HTTPException(409, detail={
                'error': 'cloud_not_ready',
                'message': 'Vuelve a conectar tu Google Cloud para ver tu pieza.'})
        return row

    def _token(owner_id: str, owner, row) -> str:
        now = time.monotonic()
        with lock:
            hit = tokens.get(owner_id)
            if hit and hit[0] > now:
                return hit[1]
        identity = ClipsOnlyIdentity(user_id=owner_id, google_subject=owner['google_subject'],
                                     project_id=row['project_id'])
        try:
            token = clips_only_token_provider(
                connection_loader=lambda _id: dict(row), cipher=cipher, cloud=cloud)(identity)
        except (CloudError, ClipsOnlyTokenError):
            raise HTTPException(409, detail={
                'error': 'cloud_not_ready',
                'message': 'Tu permiso de Google Cloud ha caducado. Vuelve a conectarlo para ver tu pieza; '
                           'ya está creada y no se te cobrará de nuevo.'}) from None
        with lock:
            tokens[owner_id] = (now + _TOKEN_TTL_SECONDS, token)
        return token

    organized: dict[tuple[str, str, str], str] = {}

    def _role(c, owner_id: str, asset_id: str) -> str | None:
        row = c.execute(
            '''SELECT r.role FROM creative_asset_revisions r JOIN creative_assets a
                 ON a.user_id=r.user_id AND a.id=r.asset_id AND a.current_revision=r.revision
               WHERE r.user_id=%s AND r.asset_id=%s''', (owner_id, asset_id)).fetchone()
        return row.get('role') if row else None

    def _organized(owner_id: str, job_id: str, adopted, role, token: str, title: str | None) -> str | None:
        """Copia ordenada (video/, imagen/, voz/, musica/, montaje/) con nombre legible; None si falla."""
        key = (owner_id, job_id, adopted.receipt.sha256)
        with lock:
            if key in organized:
                return organized[key]
        try:
            name = ensure_organized_copy(requests, token, adopted.receipt, job_id=job_id, role=role,
                                         title=_clean_title(title))
        except Exception as error:  # noqa: BLE001 — archivar es un extra: nunca tumba la vista ni la descarga.
            _LOG.warning('estudio_cloud_files_failed job=%s reason=%s', job_id, error)
            return None
        with lock:
            organized[key] = name
        return name

    def _resolve(request: Request, job_id: str):
        with database.connect() as c:
            owner = require_user(c, request)
            owner_id = str(owner['id'])
            row = _cloud_row(c, owner)
            try:
                adopted = clips_only_resolve_adopted_clip(c, user_id=owner_id, job_id=job_id)
            except ClipsOnlyDriveDeliveryStoreError:
                raise HTTPException(404, detail={
                    'error': 'clip_not_ready', 'message': 'Tu pieza aún no está lista.'}) from None
            state = clips_only_get_delivery(c, user_id=owner_id, job_id=job_id)
            role = _role(c, owner_id, adopted.asset_id)
            token = _token(owner_id, owner, row)
        return owner_id, row, adopted, state, token, role

    @router.get('/clips/{job_id}/cloud')
    def cloud_info(job_id: str, request: Request, title: str | None = None):
        owner_id, row, adopted, state, token, role = _resolve(request, job_id)
        receipt = adopted.receipt
        name = _organized(owner_id, job_id, adopted, role, token, title)
        return {
            'mimeType': receipt.mime_type,
            'fileName': name.rsplit('/', 1)[-1] if name else media_file_name(job_id, receipt.mime_type),
            'folderUrl': cloud_folder_url(receipt.bucket, name or receipt.name, row.get('project_id')),
            'driveFileId': state.delivered_file_id if state else None,
        }

    @router.get('/clips/{job_id}/media')
    def media(job_id: str, request: Request, download: int = 0, title: str | None = None):
        owner_id, _, adopted, _, token, role = _resolve(request, job_id)
        receipt = adopted.receipt
        url = (f'https://storage.googleapis.com/storage/v1/b/{quote(receipt.bucket, safe="")}'
               f'/o/{quote(receipt.name, safe="")}')
        headers = {'Authorization': f'Bearer {token}'}
        wanted = request.headers.get('range')
        if wanted and _RANGE.fullmatch(wanted.strip()):
            headers['Range'] = wanted.strip()
        upstream = requests.get(url, params={'alt': 'media', 'generation': str(receipt.generation)},
                                headers=headers, stream=True, timeout=(10, 60))
        if upstream.status_code in (401, 403):
            upstream.close()
            with lock:
                tokens.pop(owner_id, None)
            raise HTTPException(409, detail={
                'error': 'cloud_not_ready',
                'message': 'Tu Google Cloud no deja leer la pieza. Vuelve a conectarlo.'})
        if upstream.status_code not in (200, 206):
            upstream.close()
            raise HTTPException(502, detail={
                'error': 'media_unavailable', 'message': 'No se pudo leer tu pieza de tu Google Cloud ahora.'})
        filed = _organized(owner_id, job_id, adopted, role, token, title) if download else None
        name = filed.rsplit('/', 1)[-1] if filed else media_file_name(job_id, receipt.mime_type)
        out = {
            'Content-Type': receipt.mime_type,
            'Accept-Ranges': 'bytes',
            'Cache-Control': 'private, max-age=300',
            'Content-Disposition': f'{"attachment" if download else "inline"}; filename="{name}"',
        }
        for key in ('Content-Length', 'Content-Range'):
            if upstream.headers.get(key):
                out[key] = upstream.headers[key]

        def body():
            try:
                yield from upstream.iter_content(_CHUNK)
            finally:
                upstream.close()

        return StreamingResponse(body(), status_code=upstream.status_code, headers=out)

    return router
