"""Staging de medios SÍNCRONOS del Estudio (hoy, la imagen de Nano Banana) dentro del paso `google_generation`.

Veo escribe el clip él mismo en el prefijo §6 del intento y el paso `storage_adopt` lo adopta después. Una imagen
de `generateContent` llega, en cambio, con sus bytes en la respuesta (`GoogleDispatchResult.state == 'completed'`).
Para que el resto de la cadena sea la del clip (storage_adopt → 089 → entrega a Drive → Biblioteca), este módulo
sube esos bytes, create-only, al staging v2 del MISMO intento en el bucket del cliente
(`creative/staging/google/<dueño>/<intento>/outputs/…` + su manifiesto) y SOLO entonces cierra el paso de
generación (`complete_creative_step`, como el handoff de Veo), lo que promueve el `storage_adopt` dependiente.

Disciplina de dinero: aquí NO hay POST a Google; el cargo ya ocurrió y está registrado (`record_provider_returned`).
Una subida incierta o rechazada se registra como `unknown` en el diario: el handle ya es durable, así que el diario
NO marca unknown y deja el intento a la recuperación, que nunca re-POSTea (la adopción posterior encontrará o no el
objeto en staging y lo dirá con un motivo nombrado). Nunca se reintenta la generación.
"""
from __future__ import annotations

from .creative_google_envelope_v2 import EnvelopeUncertain
from .creative_google_staging_v2 import google_staging_manifest_v2, google_staging_plan_v2
from .creative_storage_contracts import ResumableStorageRequest, StorageReceipt, StorageRequest
from .creative_storage_transport import (StorageTransportError, upload_once,
                                         upload_resumable_once)

# Región del bucket de salida §6 (co-ubicado con Veo); check_bucket de GCS la espera en MAYÚSCULAS.
OUTPUT_BUCKET_LOCATION = 'US-CENTRAL1'
INLINE_STAGING_UNKNOWN = 'inline_staging_unknown'
INLINE_STAGING_INVALID = 'inline_staging_invalid'


class InlineStagingError(Exception):
    """La salida síncrona no se pudo dejar en staging (motivo nombrado en `reason`). Es POST-POST: NO es
    ValueError, para que nadie lo confunda con un rechazo pre-POST de 0 cargo."""

    def __init__(self, message: str, reason: str) -> None:
        super().__init__(message)
        self.reason = reason


def _upload(request, token: str, session) -> StorageReceipt:
    if isinstance(request, ResumableStorageRequest):
        return upload_resumable_once(request, token, session, expected_location=OUTPUT_BUCKET_LOCATION)
    if isinstance(request, StorageRequest):
        return upload_once(request, token, session, expected_location=OUTPUT_BUCKET_LOCATION)
    raise ValueError('Subida de staging no admitida.')


def output_bucket_from_prefix(output_prefix: str) -> str:
    """El bucket del prefijo §6 PERSISTIDO del intento (inmutable), no del allowlist vivo."""
    if not isinstance(output_prefix, str) or not output_prefix.startswith('gs://'):
        raise ValueError('Prefijo de salida no válido.')
    bucket = output_prefix[len('gs://'):].split('/', 1)[0]
    if not bucket:
        raise ValueError('Prefijo de salida sin bucket.')
    return bucket


def stage_inline_outputs(journal, *, authority, fence, result, output_prefix: str, preflight_receipt,
                         token: str, session) -> tuple[StorageReceipt, ...]:
    """Sube los outputs inline + manifiesto al staging v2 del intento y cierra el paso de generación.

    Devuelve los recibos de staging de los outputs. Ante un fallo registra `unknown` (el handle durable hace que
    el diario lo deje para la recuperación) y lanza `InlineStagingError`. No hace HTTP a Google."""
    try:
        bucket = output_bucket_from_prefix(output_prefix)
        plan = google_staging_plan_v2(result, bucket, authority, fence)
    except ValueError as error:
        journal.record_unknown(authority, fence, reason=INLINE_STAGING_INVALID, detail=str(error))
        raise InlineStagingError('La salida de Google no es almacenable.', INLINE_STAGING_INVALID) from None
    receipts = []
    try:
        for artifact in plan.artifacts:
            receipts.append(_upload(artifact.draft.upload, token, session))
        manifest = google_staging_manifest_v2(result, plan, tuple(receipts), preflight_receipt)
        _upload(manifest.upload, token, session)
    except (StorageTransportError, EnvelopeUncertain) as error:
        journal.record_unknown(authority, fence, reason=INLINE_STAGING_UNKNOWN, detail=type(error).__name__)
        raise InlineStagingError('No se pudo guardar la salida de Google.', INLINE_STAGING_UNKNOWN) from None
    except ValueError as error:
        journal.record_unknown(authority, fence, reason=INLINE_STAGING_INVALID, detail=str(error))
        raise InlineStagingError('La salida de Google no es almacenable.', INLINE_STAGING_INVALID) from None
    # Con los bytes ya en staging, el paso de generación queda cerrado y el storage_adopt pasa a la cola.
    journal.record_handoff_ready(authority, fence, handoff_sha256=manifest.sha256)
    return tuple(receipts)
