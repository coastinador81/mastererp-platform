"""PROMOCIÓN del clip GENERADO al espacio de inputs propios (Alargar, opción A del Consultor, 04-12-2026).

El botón «Alargar» del Estudio usará el `extend` de Veo 3.1 sobre un clip que el cliente ya generó. La puerta de
inputs de Google (bind_google_owned_inputs + clips_only_resolve_input_receipts) solo acepta filas de
`creative_owned_inputs` (migración 140) cuyo objeto cumple `_receipt_path`
(`creative/users/{owner}/assets/{uuid}/{sha256}.mp4`). El clip adoptado vive en `creative_asset_revisions` (089),
así que hoy una petición de alargar muere fail-closed. Esta pieza lo PROMUEVE sin relajar ninguna comprobación:

  FASE A (txn corta): el trabajo es del dueño y está «ready» (la MISMA regla que la tarjeta, `_clip_status`); su
      única revisión de vídeo vigente sale de `clips_only_resolve_adopted_clip` (la MISMA lectura que la entrega
      al Drive). Si el dueño ya tiene ese contenido (mismo sha256) como input propio, se devuelve ese id
      (idempotente) tras comprobar que es vídeo, 'generated', 'allowed', MP4 y del mismo tamaño.
  FASE B (SIN conexión de base): copia create-only (ifGenerationMatch=0) por el puerto `copy_create_only`,
      fijando la generación de ORIGEN, a `creative/users/{owner}/assets/{asset}/{sha256}.mp4`. El asset es un
      uuid5 del (dueño, sha256): un reintento tras un resultado incierto apunta al MISMO destino y el 412 se
      reconcilia contra lo esperado; nunca deja dos copias del mismo contenido. El recibo que vuelve debe ser
      EXACTO: mismo bucket que el origen, el nombre previsto, generación > 0, 'video/mp4', y sha256 y tamaño
      iguales a los de la revisión; y `_receipt_path` debe aceptarlo. Cualquier diferencia ⇒ fail-closed.
  FASE C (txn corta): INSERT create-only con `clips_only_record_owned_input(kind='video', origin='generated')`
      y comprobación de la fila efectiva (si el dedupe devolvió otra, la misma regla de la fase A).

El adaptador real del puerto (`clips_only_clip_promotion_storage`) reutiliza `rewrite_create_only` (flujo
cerrado 'clip_promotion': origen y destino bajo creative/users/{owner}/assets/ del mismo dueño) y verifica los
bytes por el md5Hash/crc32c que CALCULA GCS del origen en su generación fija (como la adopción de staging, H7);
el sha256 de la revisión lo re-hasheó la adopción, así que la igualdad de bytes lo traslada al destino.

STAGED + INERTE: nada vivo la llama (ni ruta ni worker); el constructor de la petición `extend` y su precio son
otra pieza. D-PROTECCIÓN: devuelve solo el id opaco del input; nunca devuelve ni registra gs://, nombres ni hashes.
VUELVE al Consultor + REA con el cableado.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Callable
from uuid import NAMESPACE_URL, UUID, uuid5

from .creative_clips_only_clip_status import _clip_status
from .creative_clips_only_drive_delivery_store import (ClipsOnlyDriveDeliveryStoreError,
                                                       clips_only_resolve_adopted_clip)
from .creative_clips_only_owned_input import ClipsOnlyOwnedInputError, clips_only_record_owned_input
from .creative_google_input_ownership import _receipt_path
from .creative_provider_adoption_transport import (ProviderAdoptionTransportUnknown, _source_gcs_checksums,
                                                   rewrite_create_only)
from .creative_storage_contracts import StorageReceipt

_HASH = re.compile(r"[0-9a-f]{64}\Z")
_MIME = "video/mp4"
_FLOW = "clip_promotion"
# Espacio de nombres FIJO del uuid5 del asset promovido: cambiarlo rompería la idempotencia de los reintentos.
_ASSET_NAMESPACE = uuid5(NAMESPACE_URL, "uonify:creative:clip-promotion:v1")


class ClipsOnlyClipPromotionError(Exception):
    """Fail-closed: el clip no se pudo promover a input propio verificado. Mensaje sin rutas ni hashes."""


class ClipsOnlyClipPromotionUncertain(ClipsOnlyClipPromotionError):
    """La copia pudo aplicarse o no: se puede reintentar (mismo destino, create-only, se reconcilia)."""


def _uuid(value: object) -> str:
    try:
        text = str(UUID(str(value)))
    except (ValueError, TypeError, AttributeError):
        raise ClipsOnlyClipPromotionError("Identificador no válido.") from None
    if text != value:
        raise ClipsOnlyClipPromotionError("Identificador no válido.")
    return text


def _positive_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def _valid_source(receipt: object) -> bool:
    return (isinstance(receipt, StorageReceipt) and isinstance(receipt.bucket, str) and receipt.bucket
            and isinstance(receipt.name, str) and receipt.name
            and _positive_int(receipt.generation) and receipt.mime_type == _MIME
            and _positive_int(receipt.byte_size)
            and isinstance(receipt.sha256, str) and bool(_HASH.fullmatch(receipt.sha256)))


def promoted_clip_asset_id(owner_id: str, sha256: str) -> str:
    """Id DETERMINISTA del input promovido para (dueño, contenido): el mismo destino en cada reintento."""
    return str(uuid5(_ASSET_NAMESPACE, f"{owner_id}:{sha256}"))


def _existing_generated_clip(c, owner_id: str, source: StorageReceipt) -> str | None:
    """Input propio del dueño con ese contenido. None si no hay; si lo hay y no es exactamente un clip
    generado vigente (vídeo, 'generated', 'allowed', MP4, mismo tamaño) ⇒ fail-closed."""
    row = c.execute(
        """SELECT id,kind,origin,mime_type,byte_size,authorization_state
           FROM creative_owned_inputs WHERE user_id=%s AND sha256=%s""",
        (owner_id, source.sha256)).fetchone()
    if not row:
        return None
    if row["authorization_state"] != "allowed":
        # MEDIA-1 de REA (04-12): ese contenido se retiró; no se vuelve a conceder por promoción (fail-closed).
        raise ClipsOnlyClipPromotionError("Ese clip se retiró de tus inputs propios (fail-closed).")
    if (row["kind"] != "video" or row["origin"] != "generated" or row["authorization_state"] != "allowed"
            or row["mime_type"] != _MIME or row["byte_size"] != source.byte_size):
        raise ClipsOnlyClipPromotionError("El contenido ya es un input propio de otro tipo (fail-closed).")
    return str(row["id"])


def _resolve_source(c, owner_id: str, job_id: str, now: datetime) -> StorageReceipt:
    """FASE A: trabajo del dueño, «ready», con UNA revisión de vídeo vigente; recibo de origen válido."""
    job = c.execute(
        """SELECT status FROM creative_execution_jobs WHERE user_id=%s AND id=%s""",
        (owner_id, job_id)).fetchone()
    if not job or _clip_status(c, {"id": owner_id}, job_id, now) != "ready":
        raise ClipsOnlyClipPromotionError("El clip no está listo o no es tuyo.")
    try:
        adopted = clips_only_resolve_adopted_clip(c, user_id=owner_id, job_id=job_id)
    except ClipsOnlyDriveDeliveryStoreError:
        raise ClipsOnlyClipPromotionError("El clip adoptado no es único y vigente.") from None
    if not _valid_source(adopted.receipt):
        raise ClipsOnlyClipPromotionError("El clip adoptado no es un MP4 verificable.")
    return adopted.receipt


def _verify_copy(receipt: object, source: StorageReceipt, dest_name: str, owner_id: str) -> StorageReceipt:
    """El recibo de la copia debe ser EXACTO; sin esto no se registra nada."""
    if (not isinstance(receipt, StorageReceipt) or receipt.bucket != source.bucket
            or receipt.name != dest_name or not _positive_int(receipt.generation)
            or receipt.mime_type != _MIME or receipt.sha256 != source.sha256
            or not _positive_int(receipt.byte_size) or receipt.byte_size != source.byte_size
            or not _receipt_path(receipt, f"creative/users/{owner_id}/assets/")):
        raise ClipsOnlyClipPromotionError("La copia del clip no coincide con el original (fail-closed).")
    return receipt


def clips_only_promote_generated_clip(database, *, owner_id: str, job_id: str,
                                      copy_create_only: Callable[..., StorageReceipt],
                                      now: datetime | None = None) -> str:
    """Promueve el clip adoptado del trabajo `job_id` a input propio de `owner_id` y devuelve su id opaco.

    `database.connect()` da una conexión por fase (nunca se retiene una durante la copia).
    `copy_create_only(source=StorageReceipt, dest_name=str) -> StorageReceipt` es el puerto de la copia
    create-only (en real, `clips_only_clip_promotion_storage`; en las pruebas, un falso)."""
    owner_id, job_id = _uuid(owner_id), _uuid(job_id)
    if not callable(copy_create_only):
        raise ClipsOnlyClipPromotionError("Puerto de copia ausente.")
    now = now or datetime.now(timezone.utc)
    with database.connect() as c:
        source = _resolve_source(c, owner_id, job_id, now)
        existing = _existing_generated_clip(c, owner_id, source)
    if existing:
        return existing
    asset_id = promoted_clip_asset_id(owner_id, source.sha256)
    dest_name = f"creative/users/{owner_id}/assets/{asset_id}/{source.sha256}.mp4"
    try:
        copied = copy_create_only(source=source, dest_name=dest_name)
    except ClipsOnlyClipPromotionError:
        raise
    except ProviderAdoptionTransportUnknown:
        raise ClipsOnlyClipPromotionUncertain("No se sabe si la copia del clip terminó.") from None
    except Exception:  # noqa: BLE001 — el mensaje del transporte no sube (puede llevar la ruta del objeto).
        raise ClipsOnlyClipPromotionError("No se pudo copiar el clip a tu espacio propio.") from None
    receipt = _verify_copy(copied, source, dest_name, owner_id)
    with database.connect() as c:
        try:
            effective = clips_only_record_owned_input(
                c, owner_id=owner_id, asset_id=asset_id, receipt=receipt, origin="generated", kind="video")
        except ClipsOnlyOwnedInputError:
            raise ClipsOnlyClipPromotionError("No se pudo registrar el clip como input propio.") from None
        checked = _existing_generated_clip(c, owner_id, source)
    if checked is None or checked != effective:
        raise ClipsOnlyClipPromotionError("El registro del clip no quedó verificable.")
    return checked


def clips_only_clip_promotion_storage(*, session, token: str, owner_id: str, allowed_buckets,
                                      expected_location: str) -> Callable[..., StorageReceipt]:
    """Adaptador REAL del puerto: `rewrite_create_only` (flujo 'clip_promotion', ifSourceGenerationMatch +
    ifGenerationMatch=0, continuación por rewriteToken) con los checksums que GCS calcula del ORIGEN en su
    generación fija como lo esperado del destino. Token PATH A del cliente; bucket en allowlist del llamador.
    INERTE: nada lo construye todavía."""
    owner_id = _uuid(owner_id)

    def copy_create_only(*, source: StorageReceipt, dest_name: str) -> StorageReceipt:
        checksums = _source_gcs_checksums(source, token, session)
        return rewrite_create_only(
            session, token, source=source, owner_user_id=owner_id, flow=_FLOW,
            dest_bucket=source.bucket, dest_name=dest_name,
            expected={"mime_type": source.mime_type, "byte_size": source.byte_size,
                      "sha256": source.sha256, "md5_base64": checksums["md5Hash"],
                      "crc32c": checksums["crc32c"]},
            allowed_buckets=allowed_buckets, expected_location=expected_location)

    return copy_create_only
