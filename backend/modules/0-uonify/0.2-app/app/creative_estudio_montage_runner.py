"""Ejecuta un montaje del Estudio (11-12-2026): piezas adoptadas → Lambda FilmCraft → MP4 en el Google Cloud del cliente.

16-12-2026 (decisión del dueño del 11-12: las piezas viven en su Google Cloud, Drive es opcional): el vídeo montado se
guarda en la carpeta ``montaje/`` de SU bucket, con nombre legible («titulo_fecha.mp4»), y el Estudio lo reproduce al
momento desde ahí (GET /api/uony/estudio/montages/{id}/media). Ya no se sube a Drive ni hace falta tenerlo conectado.

Lo lanza la ruta del montaje en un hilo de fondo tras el clic «Montar». Pasos:
1. Con la base (corto): las piezas del montaje → su recibo adoptado (089) y los tokens Cloud (lectura GCS) y Drive
   (escritura drive.file) del MISMO cliente, con las mismas comprobaciones que el preview del clip.
2. Sin base: baja cada pieza verificada (bytes y sha256 del recibo), la mide (creative_estudio_media_probe), la sube
   al cubo temporal del motor (ejecuciones/estudio/<montaje>/, caduca a los 14 días) y firma sus URL.
3. Arma el evento (creative_estudio_montage_plan) e invoca la Lambda (síncrona, hasta 15 min de plazo).
4. Baja el MP4, lo sube a la carpeta «Uonify» de su Drive y guarda el fileId en el registro del montaje.
El estado vive en Redis (MontageStore): running → delivering → ready | failed. Nunca se cobra nada al cliente.
"""
from __future__ import annotations

import json
import logging
import time
from urllib.parse import quote
from uuid import uuid4

import requests
from cryptography.fernet import Fernet

from . import creative_estudio_chat_notes as chat_notes
from .creative_clips_only_drive_delivery_store import clips_only_resolve_adopted_clip
from .creative_clips_only_live_provider import ClipsOnlyIdentity
from .creative_clips_only_token_provider import clips_only_token_provider
from .creative_estudio_cloud_files import CloudFilesError, organized_name, today
from .creative_estudio_media_probe import MediaProbeError, probe
from .creative_estudio_montage_plan import (OUTPUT, PROJECT, RECEIPT, MontagePiece, MontagePlanError,
                                            montage_event)
from .creative_storage_transport import download_verified
from .google_cloud_provider import SCOPE

logger = logging.getLogger(__name__)

BUCKET = 'uonify-dev-montaje-medida-277352717693-eu-west-1'
FUNCTION = 'uonify-dev-montaje-medida'
REGION = 'eu-west-1'
PREFIX = 'ejecuciones/estudio'
_EXTENSION = {'video/mp4': 'mp4', 'image/png': 'png', 'image/jpeg': 'jpg', 'audio/mpeg': 'mp3'}
_MAX_OUTPUT = 512 << 20
_UPLOAD = 'https://storage.googleapis.com/upload/storage/v1/b/{bucket}/o'
_MAX_NAMES = 20

FAILED = 'No se pudo montar esta vez. No tiene coste; pídemelo de nuevo si quieres.'
RECONNECT = 'Reconecta tu Google Cloud para montar tus piezas.'


class MontageRunError(Exception):
    """El montaje no se pudo hacer. `message` es para el cliente."""

    def __init__(self, message: str, code: str = 'failed') -> None:
        super().__init__(message)
        self.message, self.code = message, code


def _clients():
    import boto3
    from botocore.config import Config
    s3 = boto3.client('s3', region_name=REGION,
                      config=Config(signature_version='s3v4', s3={'addressing_style': 'virtual'}))
    lam = boto3.client('lambda', region_name=REGION,
                       config=Config(read_timeout=1000, connect_timeout=10, retries={'max_attempts': 0}))
    return s3, lam


def load_inputs(c, *, settings, cloud, drive, owner: dict, record: dict):
    """Fase con base: recibos adoptados y los dos tokens. Fail-closed como el preview del clip."""
    owner_id = str(owner['id'])
    cloud_row = c.execute(
        '''SELECT google_subject,project_id,status,project_check,refresh_encrypted,scope
           FROM google_cloud_connections WHERE user_id=%s''', (owner_id,)).fetchone()
    checks = cloud_row.get('project_check') if cloud_row else None
    if (not cloud_row or cloud_row['google_subject'] != owner.get('google_subject') or cloud_row['status'] != 'connected'
            or not isinstance(checks, dict) or checks.get('ready') is not True
            or SCOPE not in (cloud_row.get('scope') or '').split()):
        raise MontageRunError(RECONNECT, 'reconnect')
    cipher = Fernet(settings.encryption_key)
    identity = ClipsOnlyIdentity(user_id=owner_id, google_subject=owner['google_subject'],
                                 project_id=cloud_row['project_id'])
    cloud_token = clips_only_token_provider(
        connection_loader=lambda _id: dict(cloud_row), cipher=cipher, cloud=cloud)(identity)
    adopted = []
    for piece in record['pieces']:
        found = clips_only_resolve_adopted_clip(c, user_id=owner_id, job_id=piece['jobId'])
        adopted.append((piece, found))
    record['_cloudProject'] = cloud_row['project_id']
    return adopted, cloud_token


def save_to_cloud(session, token: str, bucket: str, title: str | None, body: bytes) -> dict:
    """El MP4 montado en montaje/<titulo>_<fecha>.mp4 de SU bucket, sin pisar nada (create-only, -2, -3…)."""
    day = today()
    for ordinal in range(1, _MAX_NAMES + 1):
        try:
            name = organized_name('montaje', title, day, 'video/mp4', ordinal)
        except CloudFilesError:
            break
        response = session.post(_UPLOAD.format(bucket=quote(bucket, safe='')),
                                params={'uploadType': 'media', 'name': name, 'ifGenerationMatch': '0'},
                                headers={'Authorization': f'Bearer {token}', 'Content-Type': 'video/mp4'},
                                data=body, timeout=(10, 300))
        if response.status_code == 412:
            continue
        if response.status_code in (401, 403):
            raise MontageRunError(RECONNECT, 'reconnect')
        if response.status_code != 200:
            logger.warning('montage cloud upload status=%s', response.status_code)
            raise MontageRunError(FAILED)
        item = response.json()
        return {'bucket': bucket, 'name': item.get('name', name), 'generation': str(item.get('generation', '')),
                'size': len(body)}
    raise MontageRunError(FAILED)


def run_montage(*, record: dict, adopted, cloud_token: str, store,
                session: requests.Session | None = None, clients=None) -> dict:
    """Fase sin base: bajar, medir, subir, montar y guardar en su Cloud. Devuelve {cloud, seconds}."""
    montage_id = record['id']
    s3, lam = clients or _clients()
    session = session or requests.Session()
    prefix = f'{PREFIX}/{montage_id}/{uuid4()}'
    pieces, gets = [], {}
    for number, (piece, found) in enumerate(adopted, 1):
        # Paso real a la vista del cliente (16-12): qué pieza se está preparando ahora mismo.
        # Ojo: «pieces» del registro es la lista de piezas del montaje; el avance va en progress.
        store.update(montage_id, state='running', step='preparando',
                     progress={'piece': number, 'of': len(adopted), 'kind': piece['kind']})
        receipt = found.receipt
        data = download_verified(receipt, cloud_token, session)
        try:
            measured = probe(receipt.mime_type, data)
        except MediaProbeError:
            raise MontageRunError(FAILED) from None
        extension = _EXTENSION[receipt.mime_type]
        key = f'{prefix}/inputs/{found.asset_id}.{extension}'
        s3.put_object(Bucket=BUCKET, Key=key, Body=data)
        gets[found.asset_id] = s3.generate_presigned_url(
            'get_object', Params={'Bucket': BUCKET, 'Key': key}, ExpiresIn=3600)
        trim = piece.get('trim') if piece['kind'] == 'video' else None
        pieces.append(MontagePiece(found.asset_id, piece['kind'], receipt.sha256, receipt.byte_size, extension,
                                   measured.seconds, measured.width, measured.height,
                                   trim[0] if trim else None, trim[1] if trim else None))
    out_keys = {path: f"{prefix}/out/{path.rsplit('/', 1)[-1]}" for path in (OUTPUT, PROJECT, RECEIPT)}
    puts = {path: s3.generate_presigned_url('put_object', Params={'Bucket': BUCKET, 'Key': key}, ExpiresIn=3600)
            for path, key in out_keys.items()}
    try:
        event, total = montage_event(tuple(pieces), job_id=montage_id, dispatch_id=str(uuid4()),
                                     attempt_id=str(uuid4()), get_urls=gets, put_urls=puts)
    except MontagePlanError as error:
        raise MontageRunError(str(error)) from None
    store.update(montage_id, state='running', step='montando', seconds=total)
    response = lam.invoke(FunctionName=FUNCTION, Payload=json.dumps(event).encode())
    result = json.loads(response['Payload'].read() or b'{}')
    if response.get('FunctionError') or result.get('ok') is not True:
        logger.warning('montage lambda fallo estado=%s fallos=%s', result.get('estado'),
                       str(result.get('fallos'))[:300])
        raise MontageRunError(FAILED)
    store.update(montage_id, state='delivering', step='guardando')
    body = s3.get_object(Bucket=BUCKET, Key=out_keys[OUTPUT])['Body'].read(_MAX_OUTPUT + 1)
    if not body or len(body) > _MAX_OUTPUT:
        raise MontageRunError(FAILED)
    bucket = adopted[0][1].receipt.bucket  # el bucket del cliente donde viven sus piezas
    cloud = save_to_cloud(session, cloud_token, bucket, record.get('title'), body)
    return {'cloud': cloud, 'seconds': total}


def execute(*, database, settings, cloud, drive, store, owner: dict, montage_id: str) -> None:
    """Cuerpo del hilo de fondo: nunca lanza; deja el estado final en el registro."""
    started = time.time()
    try:
        record = store.get(montage_id)
        with database.connect() as c:
            adopted, cloud_token = load_inputs(
                c, settings=settings, cloud=cloud, drive=drive, owner=owner, record=record)
        delivered = run_montage(record=record, adopted=adopted, cloud_token=cloud_token, store=store)
        saved = {**delivered['cloud'], 'project': record.get('_cloudProject')}
        store.update(montage_id, state='ready', step=None, fileId=None, cloud=saved,
                     seconds=delivered['seconds'], message=None)
        logger.info('montage ready ms=%s', round((time.time() - started) * 1000))
        chat_notes.settle(database, owner, montage_id, 'ready')
    except MontageRunError as error:
        store.update(montage_id, state='failed', step=None, message=error.message, code=error.code)
        chat_notes.settle(database, owner, montage_id, 'failed')
    except Exception as error:  # noqa: BLE001 - el hilo no puede morir sin estado
        logger.warning('montage fallo error_class=%s', type(error).__name__)
        store.update(montage_id, state='failed', step=None, message=FAILED, code='failed')
        chat_notes.settle(database, owner, montage_id, 'failed')
    finally:
        store.release(montage_id)
