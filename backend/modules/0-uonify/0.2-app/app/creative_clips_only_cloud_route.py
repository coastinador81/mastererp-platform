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
from fastapi.responses import FileResponse, StreamingResponse

from .creative_clips_only_drive_delivery import DELIVERABLE_MIMES
from .creative_clips_only_drive_delivery_store import (
    ClipsOnlyDriveDeliveryStoreError, clips_only_get_delivery,
    clips_only_resolve_adopted_clip)
from .creative_clips_only_live_provider import ClipsOnlyIdentity
from .creative_clips_only_token_provider import (ClipsOnlyTokenError,
                                                 clips_only_token_provider)
from datetime import datetime, timezone
from uuid import UUID

from .creative_asset_registry import revoke_creative_asset
from .creative_clips_only_clip_status import quote_job_status
from .creative_estudio_cloud_files import delete_piece_files, ensure_organized_copy
from .creative_estudio_media_cache import MediaDiskCache
from .security import require_origin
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
    media_cache = MediaDiskCache()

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
        params = {'alt': 'media', 'generation': str(receipt.generation)}
        # 17-12-2026: ya vista una vez, la pieza sale del disco del servidor (con Range), sin volver a Google.
        cached = media_cache.hit(receipt)
        if cached:
            filed = _organized(owner_id, job_id, adopted, role, token, title) if download else None
            name = filed.rsplit('/', 1)[-1] if filed else media_file_name(job_id, receipt.mime_type)
            return FileResponse(cached, media_type=receipt.mime_type, headers={
                'Cache-Control': 'private, max-age=86400',
                'Content-Disposition': f'{"attachment" if download else "inline"}; filename="{name}"'})
        upstream = requests.get(url, params=params, headers=headers, stream=True, timeout=(10, 60))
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
            # 12-12-2026: la pieza no cambia; un día en la caché del navegador evita volver a bajarla.
            'Cache-Control': 'private, max-age=86400',
            'Content-Disposition': f'{"attachment" if download else "inline"}; filename="{name}"',
        }
        for key in ('Content-Length', 'Content-Range'):
            if upstream.headers.get(key):
                out[key] = upstream.headers[key]

        # Pieza entera (sin Range o desde el byte 0 hasta el final): se guarda a la vez en el disco del servidor.
        whole = upstream.status_code == 200 or (upstream.headers.get('Content-Range', '').startswith('bytes 0-')
                                                and upstream.headers.get('Content-Length') == str(receipt.byte_size))
        copy = media_cache.writer(receipt) if whole else None

        def body():
            try:
                for chunk in upstream.iter_content(_CHUNK):
                    if copy:
                        copy.write(chunk)
                    yield chunk
            finally:
                upstream.close()
                if copy:
                    copy.close()

        return StreamingResponse(body(), status_code=upstream.status_code, headers=out)

    # Borrar piezas (boceto v3, 11-12-2026): la papelera de la pieza la quita de la Biblioteca (todas sus formas:
    # creada, fallida o sin crear), revoca su asset (nada vuelve a usarla) y borra sus archivos del Cloud del cliente.
    # La tabla es de esta ruta: las migraciones viven en otro repositorio, así que se crea aquí si falta.
    _HIDDEN_DDL = '''CREATE TABLE IF NOT EXISTS creative_estudio_hidden_pieces(
        user_id uuid NOT NULL, quote_id uuid NOT NULL, hidden_at timestamptz NOT NULL DEFAULT now(),
        PRIMARY KEY (user_id, quote_id))'''
    ready = {'table': False}

    def _hidden_table(c):
        if not ready['table']:
            c.execute(_HIDDEN_DDL)
            ready['table'] = True

    @router.get('/pieces/hidden')
    def hidden_pieces(request: Request):
        with database.connect() as c:
            owner = require_user(c, request)
            _hidden_table(c)
            rows = c.execute('SELECT quote_id FROM creative_estudio_hidden_pieces WHERE user_id=%s',
                             (str(owner['id']),)).fetchall()
        return {'quoteIds': [str(r['quote_id']) for r in rows]}

    @router.delete('/pieces/{quote_id}')
    def delete_piece(quote_id: str, request: Request):
        require_origin(request, settings.origin)
        try:
            quote_uuid = str(UUID(quote_id))
        except (ValueError, TypeError):
            raise HTTPException(404, detail={'error': 'piece_not_found', 'message': 'Esa pieza no existe.'}) from None
        files = None
        with database.connect() as c:
            owner = require_user(c, request)
            owner_id = str(owner['id'])
            quote_row = c.execute(
                '''SELECT id, expires_at, quote_snapshot FROM creative_execution_quotes
                   WHERE user_id=%s AND id=%s''', (owner_id, quote_uuid)).fetchone()
            if not quote_row:
                raise HTTPException(404, detail={'error': 'piece_not_found', 'message': 'Esa pieza no existe.'})
            state = quote_job_status(c, owner, quote_row, datetime.now(timezone.utc))
            if state.get('status') in ('queued', 'creating'):
                raise HTTPException(409, detail={
                    'error': 'piece_busy', 'message': 'Se está creando. Podrás borrarla cuando termine.'})
            job_id = state.get('jobId')
            if job_id:
                try:
                    adopted = clips_only_resolve_adopted_clip(c, user_id=owner_id, job_id=job_id)
                except ClipsOnlyDriveDeliveryStoreError:
                    adopted = None
                if adopted:
                    current = c.execute(
                        'SELECT current_revision FROM creative_assets WHERE user_id=%s AND id=%s',
                        (owner_id, adopted.asset_id)).fetchone()
                    revoke_creative_asset(c, owner, UUID(adopted.asset_id),
                                          expected_revision=int(current['current_revision']),
                                          reason='Borrada por el cliente en Estudio')
                    files = (adopted, _role(c, owner_id, adopted.asset_id))
            _hidden_table(c)
            c.execute('''INSERT INTO creative_estudio_hidden_pieces(user_id, quote_id) VALUES (%s,%s)
                         ON CONFLICT DO NOTHING''', (owner_id, quote_uuid))
            cloud_row = (c.execute(
                '''SELECT google_subject,project_id,status,project_check,refresh_encrypted,scope
                   FROM google_cloud_connections WHERE user_id=%s''', (owner_id,)).fetchone()
                if files else None)
        removed = 0
        if files and cloud_row:
            adopted, role = files
            try:
                token = _token(owner_id, owner, cloud_row)
                removed = delete_piece_files(requests, token, adopted.receipt, job_id=job_id, role=role)
                with lock:
                    for key in [k for k in organized if k[0] == owner_id and k[1] == job_id]:
                        organized.pop(key, None)
            except Exception as error:  # noqa: BLE001 — la pieza ya no se ve ni se usa; el archivo queda para limpiar.
                _LOG.warning('estudio_piece_files_not_deleted job=%s reason=%s', job_id, error)
        return {'quoteId': quote_uuid, 'deleted': True, 'cloudFilesDeleted': removed}

    return router
