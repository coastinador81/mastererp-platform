"""Estudio paso 4.1 «Elementos» (07-12): VER la foto de cada elemento — portada y abrir. Sin gasto de modelo.

Diseño Consultor CONSULTOR-ELEMENTOS-FOTOS-20261207 (APROBADO D1-D8) + Ciberseguridad CIBER-ELEMENTOS-FOTOS-20261207
(C-CARVE, C-THUMB; C-CACHE ya cerrada: /api/* en CloudFront Managed-CachingDisabled).

ALCANCE DE ESTE INCREMENTO: SOLO LA LECTURA (D1, D3, D4, D5, D7, D8). AÑADIR fotos (D2), EDITAR (PATCH) y BORRAR
(DELETE) quedan para incrementos posteriores: el PATCH del tipo y el borrado duro/blando tienen semántica que
decide el dueño (carriles «Dueño» del Consultor); construir sobre eso sin su decisión arriesga un bucle de
corrección (regla 4 del dueño). Aquí NO hay POST/PATCH/DELETE ni cambio del mapa de topes de cuerpo (D2).

  GET /api/uony/estudio/elements/{element_id}/photos/{pos}   (pos 0..2; opcional ?variant=thumb)
    → 200 con los BYTES de la imagen (image/jpeg o image/png). CARD-SAFE (D3 / D-PROTECCIÓN): ni gs://, ni
      bucket, ni object name, ni generación, ni sha, ni project-id en cabeceras, cuerpo o URL. Content-Disposition
      inline con filename GENÉRICO.
    Autorización: dueño de SESIÓN (require_user + _active_user, vía preparar_subida) + allowlist piloto
      creative_upload_pilot_user_ids (D8, fail-closed 403), por simetría con la subida.
    Precondición Cloud viva para el token PATH A del cliente: 409 cloud_not_ready si caducada/no conectada (D5).
    Resolución SIEMPRE server-side por (user_id, element_id, position) → creative_owned_inputs allowed + kind
      'image' + mime jpeg/png; fail-closed 404 (D4). El id y la posición de la URL solo son clave DENTRO del
      espacio del PROPIO usuario (anti-IDOR): ningún lookup usa el id/posición sin el user_id de la sesión.
    Entrega: download_verified (búfer en RAM, verifica sha256 + byte_size ANTES de enviar un solo byte; nada en
      disco de AWS, solo tránsito). DESVIACIÓN acotada del diseño: el Consultor sugería StreamingResponse para la
      imagen completa (integridad a-posteriori, que Ciberseguridad ACEPTA); búfer+verificar-antes da integridad
      ANTES de enviar en AMBOS caminos (completa y miniatura) y permite mapear 503/409/404 antes del 200. ≤10 MiB.
    Caché (D1): el objeto es INMUTABLE (generación fija) → Cache-Control private, max-age, immutable + ETag OPACO
      (HMAC con clave dominio-separada sobre input_id+generation+variant; nunca el sha ni la generación cruda) +
      If-None-Match → 304 DESPUÉS de autorizar (un ETag presentado JAMÁS cortocircuita la propiedad). Exige el
      carve-out del no-store en main.py (setdefault), acotado a quien ya fijó su Cache-Control (C-CARVE).
    ?variant=thumb (D7/C-THUMB): Pillow reescala en RAM sobre el búfer YA verificado, con guarda anti-bomba
      (DecompressionBombWarning=error + tope de píxeles 25M aplicado TAMBIÉN a PNG + allowlist de formato + único
      frame). La imagen completa NO pasa por Pillow. No baja la lectura de GCS (miniatura almacenada = futuro D7).
    Errores {"error","message"} genéricos, sin encadenar la causa (from None): 404 element_not_found /
      404 photo_not_found / 409 cloud_not_ready / 403 pilot_only / 503 photo_unavailable. Nunca 500 crudo.
"""
from __future__ import annotations

import hashlib
import hmac
import warnings
from io import BytesIO
from uuid import UUID

import requests
from cryptography.fernet import Fernet
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response
from PIL import Image, UnidentifiedImageError
from starlette.concurrency import run_in_threadpool

from .creative_clips_only_token_provider import ClipsOnlyTokenError
from .creative_estudio_upload_phases import cerrar_sesion, preparar_subida
from .creative_generation_ledger import _active_user
from .creative_media_inspection import MAX_IMAGE_PIXELS
from .creative_storage_contracts import StorageReceipt
from .creative_storage_transport import StorageTransportError, download_verified
from .google_cloud_provider import CloudError

RUTA = "/api/uony/estudio/elements/{element_id}/photos/{pos}"
MAX_POS = 2  # posiciones 0..2 (hasta 3 fotos por elemento)
THUMB_LADO = 512  # lado máximo de la miniatura en px
CACHE = "private, max-age=86400, immutable"
_ETAG_DOMINIO = b"uonify/estudio/elemento-foto/etag/v1"
_MIMES = {"image/jpeg": ("jpg", "JPEG"), "image/png": ("png", "PNG")}


def _fallar(status: int, code: str, message: str):
    # `from None`: si se llama dentro de un except, la causa (que puede llevar una URL firmada, un gs:// o el sha)
    # no se encadena al traceback de los registros ni se filtra al navegador.
    raise HTTPException(status, detail={"error": code, "message": message}) from None


def _clave_etag(settings) -> bytes:
    """Clave dedicada y dominio-separada para el HMAC del ETag (C-ETAG: no reusar otra clave)."""
    return hmac.new(settings.encryption_key, _ETAG_DOMINIO, hashlib.sha256).digest()


def _etag(settings, input_id: str, generation: int, variant: str) -> str:
    cuerpo = f"{input_id}|{generation}|{variant}".encode()
    marca = hmac.new(_clave_etag(settings), cuerpo, hashlib.sha256).hexdigest()
    return f'"{marca}"'  # ETag fuerte, entre comillas


def _if_none_match_casa(cabecera: str | None, etag: str) -> bool:
    """Compara If-None-Match con el ETag en tiempo constante. Soporta lista separada por comas y '*'."""
    if not cabecera:
        return False
    for bruto in cabecera.split(","):
        candidato = bruto.strip()
        if candidato == "*":
            return True
        if candidato.startswith("W/"):
            candidato = candidato[2:]
        if len(candidato) == len(etag) and hmac.compare_digest(candidato, etag):
            return True
    return False


def _miniatura(data: bytes, pil_format: str) -> bytes:
    """C-THUMB: sobre el búfer YA verificado (sha256). Guarda anti-bomba + tope de píxeles 25M (incl. PNG) +
    allowlist de formato + único frame ANTES de decodificar. Fallo → el caller responde 503, nunca 500 ni bytes
    sin reescalar."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(data)) as img:
                if img.format != pil_format or getattr(img, "n_frames", 1) != 1:
                    raise ValueError("formato o framing no admitido para miniatura")
                ancho, alto = img.size
                if ancho * alto > MAX_IMAGE_PIXELS:  # tope de PÍXELES, también para PNG
                    raise ValueError("imagen demasiado grande para miniatura")
                img.load()
                img.thumbnail((THUMB_LADO, THUMB_LADO))
                salida = BytesIO()
                if pil_format == "JPEG":
                    img.convert("RGB").save(salida, format="JPEG", quality=82, optimize=True)
                else:
                    img.save(salida, format="PNG", optimize=True)
                return salida.getvalue()
    except (ValueError, OSError, UnidentifiedImageError, Image.DecompressionBombWarning):
        _fallar(503, "photo_unavailable", "No se pudo mostrar la foto ahora. Reinténtalo.")


def routes(settings, database, cloud):
    router = APIRouter()
    cipher = Fernet(settings.encryption_key)

    def _resolver(c, owner, destino: dict, element_id: str, pos: int) -> None:
        """Corre DENTRO de la txn corta de preparar_subida (tras pilot + conexión Cloud). Resuelve la foto
        SIEMPRE por el user_id del dueño de sesión; fail-closed 404. Deja el recibo listo en `destino`."""
        _active_user(c, owner)  # cuenta activa + misma identidad, igual que listar/crear
        owner_id = str(owner["id"])
        try:
            eid = str(UUID(str(element_id)))
        except (ValueError, TypeError, AttributeError):
            _fallar(404, "element_not_found", "Ese elemento no es tuyo o no existe.")
        if not 0 <= pos <= MAX_POS:
            _fallar(404, "photo_not_found", "Esa foto no existe.")
        el = c.execute(
            "SELECT id FROM creative_elements WHERE user_id=%s AND id=%s", (owner_id, eid)).fetchone()
        if not el:
            _fallar(404, "element_not_found", "Ese elemento no es tuyo o no existe.")
        ref = c.execute(
            """SELECT input_id FROM creative_element_references
               WHERE user_id=%s AND element_id=%s AND position=%s""",
            (owner_id, eid, pos)).fetchone()
        if not ref:
            _fallar(404, "photo_not_found", "Esa foto no existe.")
        owned = c.execute(
            """SELECT sha256,storage_bucket,storage_name,storage_generation,mime_type,byte_size,kind,
                      authorization_state
               FROM creative_owned_inputs WHERE user_id=%s AND id=%s""",
            (owner_id, ref["input_id"])).fetchone()
        if (not owned or owned["authorization_state"] != "allowed" or owned["kind"] != "image"
                or owned["mime_type"] not in _MIMES):
            _fallar(404, "photo_not_found", "Esa foto no existe.")
        destino["input_id"] = str(ref["input_id"])
        destino["mime"] = owned["mime_type"]
        destino["receipt"] = StorageReceipt(
            bucket=owned["storage_bucket"], name=owned["storage_name"],
            generation=owned["storage_generation"], mime_type=owned["mime_type"],
            byte_size=owned["byte_size"], sha256=owned["sha256"])

    def _preparar(request, element_id: str, pos: int, destino: dict):
        """FASE 1 compartida con /uploads: pilot (403) + conexión (409) + token PATH A; y en la misma txn la
        resolución server-side. Traduce los errores con MENSAJES de LECTURA (mismos códigos y estados)."""
        try:
            return preparar_subida(
                settings=settings, database=database, cloud=cloud, cipher=cipher, request=request,
                comprobar=lambda c, owner: _resolver(c, owner, destino, element_id, pos))
        except ClipsOnlyTokenError:
            _fallar(503, "photo_unavailable", "No se pudo mostrar la foto ahora. Reinténtalo.")
        except CloudError as error:
            if error.code == "reauthorize":
                _fallar(409, "cloud_not_ready", "Conecta tu Google Cloud para ver tus fotos.")
            _fallar(503, "photo_unavailable", "No se pudo mostrar la foto ahora. Reinténtalo.")
        except HTTPException as error:
            detalle = error.detail if isinstance(error.detail, dict) else {}
            code = detalle.get("error")
            if code == "pilot_only":
                _fallar(403, "pilot_only", "La función no está disponible para tu cuenta.")
            if code == "cloud_not_ready":
                _fallar(409, "cloud_not_ready", "Conecta tu Google Cloud para ver tus fotos.")
            if code == "upload_unavailable":
                _fallar(503, "photo_unavailable", "No se pudo mostrar la foto ahora. Reinténtalo.")
            raise  # mis 404 (element/photo) y los de _active_user pasan tal cual

    def _servir(request, element_id: str, pos: int, variant: str | None):
        destino: dict = {}
        fase = _preparar(request, element_id, pos, destino)
        es_thumb = variant == "thumb"
        etag = _etag(settings, destino["input_id"], destino["receipt"].generation,
                     "thumb" if es_thumb else "full")
        cabeceras = {"Cache-Control": CACHE, "ETag": etag}
        if _if_none_match_casa(request.headers.get("if-none-match"), etag):
            return Response(status_code=304, headers=cabeceras)
        session = requests.Session()
        try:
            data = download_verified(destino["receipt"], fase.token, session)
        except (StorageTransportError, ValueError):
            _fallar(503, "photo_unavailable", "No se pudo mostrar la foto ahora. Reinténtalo.")
        finally:
            cerrar_sesion(session)
        ext, pil_format = _MIMES[destino["mime"]]
        if es_thumb:
            data = _miniatura(data, pil_format)
        cabeceras["Content-Disposition"] = f'inline; filename="foto.{ext}"'
        return Response(content=data, media_type=destino["mime"], headers=cabeceras)

    @router.get(RUTA)
    async def obtener_foto(request: Request, element_id: str, pos: int):
        variant = request.query_params.get("variant")
        return await run_in_threadpool(_servir, request, element_id, pos, variant)

    return router
