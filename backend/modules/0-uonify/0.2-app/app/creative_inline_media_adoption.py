"""Adopción (paso `storage_adopt`) de un medio SÍNCRONO del Estudio: imagen, voz en off o música.

La generación ya dejó los bytes, create-only, en el staging v2 de SU intento (creative_inline_media_staging):
`creative/staging/google/<dueño>/<intento padre>/outputs/0000/0000/<sha256>.<ext>`. Aquí, sin POST a Google:
  1. se LISTA read-only la carpeta `manifest/` del intento padre (el dueño y el intento salen del prefijo §6
     PERSISTIDO del padre, nunca de texto libre), se exige UN solo manifiesto `<sha256>.json`, se descarga
     verificando tamaño y sha256 y se comprueba que es del MISMO dueño, intento y petición, con UN solo output
     en `outputs/0000/0000/` (el manifiesto lleva la geometría de la imagen que pide el registro 089);
  2. se reescribe create-only a su nombre canónico `creative/users/<dueño>/assets/<asset>/<sha256>.<ext>`
     (`adopt_google_staging_once`: comprueba los checksums que calcula GCS del origen en el destino);
  3. se registra el asset en 089 y se cierra el paso (`journal.record_succeeded`), igual que el clip.

Mismos finales nombrados que la adopción del clip: incierto ⇒ `unknown` (en storage_adopt se re-encola, sin
cargo extra); determinista ⇒ `failed`. D-PROTECCIÓN: los motivos son [a-z0-9_:], sin rutas ni ids.
"""
from __future__ import annotations

import logging
import json
import re
from hashlib import sha256
from urllib.parse import quote

import requests

from .creative_composite_quote import canonical_json
from .creative_envelope_journal import AdoptionRevisionConflict, EnvelopeJournalError
from .creative_google_staging_adoption import google_manifest_output_adoption_request
from .creative_google_staging_manifest_reader import (MANIFEST_MIME, GoogleManifestReadError,
                                                      google_manifest_download_endpoint)
from .creative_provider_adoption_transport import (ProviderAdoptionTransportConflict,
                                                   ProviderAdoptionTransportError,
                                                   ProviderAdoptionTransportUnknown,
                                                   adopt_google_staging_once)
from .creative_storage_contracts import StorageReceipt
from .creative_storage_transport import StorageTransportError, require_private_bucket

INLINE_STAGING_ABSENT = 'inline_staging_absent'
INLINE_STAGING_AMBIGUOUS = 'inline_staging_ambiguous'
INLINE_STAGING_LIST_UNKNOWN = 'inline_staging_list_unknown'
INLINE_STAGING_LIST_INVALID = 'inline_staging_list_invalid'
INLINE_ADOPTION_INVALID = 'inline_adoption_invalid'
INLINE_ADOPTION_CONFLICT = 'inline_adoption_conflict'
INLINE_ADOPTION_UNKNOWN = 'inline_adoption_unknown'
INLINE_ADOPTION_REJECTED = 'inline_adoption_rejected'
INLINE_FINALIZE_INVALID = 'inline_finalize_invalid'
INLINE_REVISION_CONFLICT = 'inline_revision_conflict'

# Medios síncronos que el Estudio adopta por esta vía y su rol/extensión canónicos.
INLINE_MEDIA = {'image/png': (('generated_image',), 'png', 'image'),
                'image/jpeg': (('generated_image',), 'jpg', 'image'),
                'audio/mpeg': (('generated_music', 'generated_voice_mp3'), 'mp3', 'audio')}
_PARENT_PREFIX = re.compile(
    r'gs://(?P<bucket>[a-z0-9][a-z0-9._-]{1,220}[a-z0-9])/creative/staging/google/'
    r'(?P<owner>[0-9a-f-]{36})/(?P<attempt>[0-9a-f-]{36})/provider/[0-9a-f-]{36}/')
_HASH = re.compile(r'[0-9a-f]{64}')
_MAX_MANIFEST_BYTES = 4 * 1024 * 1024


class InlineListUnknown(Exception):
    """Listado incierto (red/5xx/permiso)."""


class InlineListInvalid(ValueError):
    """Listado o prefijo no verificables (determinista)."""


def parent_staging(parent_output_prefix: str) -> tuple[str, str, str]:
    """(bucket, dueño, intento) del intento padre, desde su prefijo §6 persistido."""
    match = _PARENT_PREFIX.fullmatch(parent_output_prefix) if isinstance(parent_output_prefix, str) else None
    if not match:
        raise InlineListInvalid('Prefijo del intento padre no válido.')
    return match.group('bucket'), match.group('owner'), match.group('attempt')


def _manifest_receipt(item: object, bucket: str, folder: str) -> StorageReceipt:
    if not isinstance(item, dict) or item.get('bucket') not in (None, bucket):
        raise InlineListInvalid('Objeto de staging no verificable.')
    name = item.get('name')
    base = name[len(folder):] if isinstance(name, str) and name.startswith(folder) else ''
    digest = base[:-len('.json')] if base.endswith('.json') else ''
    metadata = item.get('metadata') if isinstance(item.get('metadata'), dict) else {}
    try:
        generation, size = int(item.get('generation')), int(item.get('size'))
    except (TypeError, ValueError):
        raise InlineListInvalid('Objeto de staging no verificable.') from None
    if (not _HASH.fullmatch(digest) or item.get('contentType') != MANIFEST_MIME
            or metadata.get('sha256') != digest or generation <= 0 or not 0 < size <= _MAX_MANIFEST_BYTES):
        raise InlineListInvalid('Manifiesto de staging con forma no esperada.')
    return StorageReceipt(bucket, name, generation, MANIFEST_MIME, size, digest)


def _get(session, url: str, token: str):
    try:
        return session.request('GET', url, headers={'Authorization': 'Bearer ' + token},
                               timeout=(10, 30), allow_redirects=False)
    except requests.RequestException:
        raise InlineListUnknown('Lectura de staging interrumpida.') from None


def _list_manifest(bucket: str, folder: str, token: str, session) -> StorageReceipt | None:
    url = (f'https://storage.googleapis.com/storage/v1/b/{bucket}/o?prefix={quote(folder, safe="")}'
           '&maxResults=16&fields=items(name,bucket,generation,size,contentType,metadata),nextPageToken')
    response = _get(session, url, token)
    try:
        code = response.status_code
        if code in (401, 403, 404, 408, 429) or code >= 500:
            raise InlineListUnknown('El listado de staging no es verificable.')
        if code != 200:
            raise InlineListInvalid('El listado de staging fue rechazado.')
        try:
            payload = response.json()
        except (ValueError, requests.RequestException):
            raise InlineListUnknown('El listado de staging no es legible.') from None
    finally:
        response.close()
    if not isinstance(payload, dict) or payload.get('nextPageToken'):
        raise InlineListInvalid('El listado de staging no es verificable.')
    items = payload.get('items') or []
    if not isinstance(items, list) or len(items) > 1:
        raise InlineListInvalid('El staging no tiene un único manifiesto.')
    return _manifest_receipt(items[0], bucket, folder) if items else None


def _download_manifest(receipt: StorageReceipt, token: str, session) -> dict:
    try:
        endpoint = google_manifest_download_endpoint(receipt)
    except GoogleManifestReadError:
        raise InlineListInvalid('Manifiesto de staging no descargable.') from None
    response = _get(session, endpoint, token)
    try:
        if response.status_code in (401, 403, 404, 408, 429) or response.status_code >= 500:
            raise InlineListUnknown('El manifiesto de staging no es legible ahora.')
        if response.status_code != 200:
            raise InlineListInvalid('El manifiesto de staging fue rechazado.')
        data = response.content
    finally:
        response.close()
    if (not isinstance(data, bytes) or len(data) != receipt.byte_size
            or sha256(data).hexdigest() != receipt.sha256):
        raise InlineListInvalid('Los bytes del manifiesto no coinciden con su nombre.')
    try:
        snapshot = json.loads(data)
    except (UnicodeDecodeError, ValueError):
        raise InlineListInvalid('El manifiesto de staging no es JSON.') from None
    if canonical_json(snapshot).encode() != data:
        raise InlineListInvalid('El manifiesto de staging no es canónico.')
    return snapshot


def staged_inline_output(parent_output_prefix: str, *, request_sha256: str, token: str,
                         session: requests.Session, expected_location: str) -> dict | None:
    """El ÚNICO output del manifiesto de staging del intento padre (dict del manifiesto v2), o None si la
    generación no dejó manifiesto. READ-ONLY. Fail-closed si el manifiesto no es de ese dueño/intento/petición."""
    bucket, owner, attempt = parent_staging(parent_output_prefix)
    if not isinstance(token, str) or not token:
        raise InlineListInvalid('Autorización Cloud Storage ausente.')
    try:
        require_private_bucket(bucket, expected_location, token, session)
    except StorageTransportError as error:
        raise InlineListUnknown('No se pudo verificar el bucket de staging.') from error
    receipt = _list_manifest(bucket, f'creative/staging/google/{owner}/{attempt}/manifest/', token, session)
    if receipt is None:
        return None
    snapshot = _download_manifest(receipt, token, session)
    if not isinstance(snapshot, dict):
        raise InlineListInvalid('El manifiesto no es un objeto.')
    authority, fence = snapshot.get('authority'), snapshot.get('fence')
    dispatch, outputs = snapshot.get('dispatchReceipt'), snapshot.get('outputs')
    if (snapshot.get('schemaVersion') != 2 or snapshot.get('kind') != 'google_staging_manifest'
            or snapshot.get('publicationAuthorized') is not False
            or not isinstance(authority, dict) or authority.get('ownerUserId') != owner
            or authority.get('requestSha256') != request_sha256
            or not isinstance(fence, dict) or fence.get('attemptId') != attempt
            or not isinstance(dispatch, dict) or dispatch.get('state') != 'completed'
            or dispatch.get('attemptId') != attempt or dispatch.get('requestSha256') != request_sha256
            or not isinstance(outputs, list) or len(outputs) != 1 or not isinstance(outputs[0], dict)):
        raise InlineListInvalid('El manifiesto no es de este intento o no trae un único output.')
    item = outputs[0]
    staged = item.get('stagingStorageReceipt')
    media = INLINE_MEDIA.get(item.get('mimeType'))
    if (media is None or item.get('role') not in media[0] or not isinstance(staged, dict)
            or staged.get('bucket') != bucket
            or staged.get('name') != (f'creative/staging/google/{owner}/{attempt}/outputs/0000/0000/'
                                      f'{item.get("sha256")}.{media[1]}')
            or not isinstance(item.get('metadata'), dict) or item['metadata'].get('kind') != media[2]):
        raise InlineListInvalid('El output del manifiesto no es un medio síncrono admitido.')
    return item


def _resolver(request, revision: int, owner_project_id):
    def resolve(_authority, _fence, receipt):
        expected = request.draft.expected
        if (not isinstance(receipt, StorageReceipt) or receipt.bucket != expected.bucket
                or receipt.name != expected.name or receipt.sha256 != expected.sha256):
            raise ValueError('El recibo adoptado no corresponde al draft de la adopción.')
        return request.draft, revision, owner_project_id
    return resolve


def adopt_inline_output(journal, authority, fence, ctx, session: requests.Session, outcome):
    """Lista → rewrite create-only → 089 + cierre. `outcome(state, reasons=(), receipt=None)` construye el
    `AdoptionOutcome` del runner (inyectado para no importar el runner aquí)."""
    try:
        item = staged_inline_output(ctx.expected_output_prefix, request_sha256=authority.request_sha256,
                                    token=ctx.token, session=session,
                                    expected_location=ctx.expected_location)
    except InlineListUnknown:
        journal.record_unknown(authority, fence, reason=INLINE_STAGING_LIST_UNKNOWN)
        return outcome('unknown', (INLINE_STAGING_LIST_UNKNOWN,))
    except ValueError:
        journal.record_failed(authority, fence, reason=INLINE_STAGING_LIST_INVALID)
        return outcome('failed', (INLINE_STAGING_LIST_INVALID,))
    if item is None:
        # La generación cierra su paso SOLO después de subir los bytes: no hay ventana de render que esperar.
        journal.record_failed(authority, fence, reason=INLINE_STAGING_ABSENT)
        return outcome('failed', (INLINE_STAGING_ABSENT,))
    journal.record_adopting(authority, fence)
    try:
        # El asset del job (mismo criterio que el clip: uuid5 del job y la operación, idempotente en re-drive).
        request = google_manifest_output_adoption_request({**item, 'assetId': ctx.asset_id})
        result = adopt_google_staging_once(request, ctx.token, session,
                                           expected_location=ctx.expected_location)
    except ProviderAdoptionTransportConflict:
        journal.record_failed(authority, fence, reason=INLINE_ADOPTION_CONFLICT)
        return outcome('failed', (INLINE_ADOPTION_CONFLICT,))
    except (ProviderAdoptionTransportUnknown, StorageTransportError):
        journal.record_unknown(authority, fence, reason=INLINE_ADOPTION_UNKNOWN)
        return outcome('unknown', (INLINE_ADOPTION_UNKNOWN,))
    except ProviderAdoptionTransportError as error:
        # 11-12: código HTTP y motivo enum de GCS (sin mensaje ni rutas) para saber por qué se rechazó.
        logging.getLogger('uonify.creative').warning(
            'inline_adoption_rejected http=%s reason=%s', getattr(error, 'http_status', None),
            getattr(error, 'gcs_reason', None))
        journal.record_failed(authority, fence, reason=INLINE_ADOPTION_REJECTED)
        return outcome('failed', (INLINE_ADOPTION_REJECTED,))
    except ValueError:
        journal.record_failed(authority, fence, reason=INLINE_ADOPTION_INVALID)
        return outcome('failed', (INLINE_ADOPTION_INVALID,))
    if not isinstance(result, StorageReceipt):
        # Rewrite no terminado en un POST (objeto grande): otra vuelta del runner lo continúa.
        return outcome('adopting_continuation')
    journal.asset_draft_resolver = _resolver(request, ctx.revision, ctx.owner_project_id)
    try:
        journal.record_succeeded(authority, fence, storage_receipts=(result,))
    except AdoptionRevisionConflict:
        journal.record_failed(authority, fence, reason=INLINE_REVISION_CONFLICT)
        return outcome('failed', (INLINE_REVISION_CONFLICT,))
    except (ValueError, EnvelopeJournalError):
        journal.record_failed(authority, fence, reason=INLINE_FINALIZE_INVALID)
        return outcome('failed', (INLINE_FINALIZE_INVALID,))
    return outcome('adopted', (), result)
