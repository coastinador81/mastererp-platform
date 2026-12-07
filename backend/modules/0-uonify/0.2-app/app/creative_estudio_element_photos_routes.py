"""Estudio paso 4.1 «Elementos» (07-12): VER la foto de cada elemento — portada y abrir. Sin gasto de modelo.

Diseño Consultor CONSULTOR-ELEMENTOS-FOTOS-20261207 (APROBADO D1-D8) + Ciberseguridad CIBER-ELEMENTOS-FOTOS-20261207
(C-CARVE, C-THUMB; C-CACHE ya cerrada) + veredicto CONSULTOR-SERVIDOR-ELEMENTOS-FOTOS-INC1-20261207 (A1, A2).

ALCANCE DE ESTE INCREMENTO: SOLO LA LECTURA (D1, D3, D4, D5, D7, D8). AÑADIR fotos (D2), EDITAR (PATCH) y BORRAR
(DELETE) quedan para incrementos posteriores: el PATCH del tipo y el borrado duro/blando los decide el dueño
(carriles «Dueño» del Consultor); A3 (semántica del 404 y de la caché immutable frente al reemplazo) también va
con el incremento de editar/borrar. Aquí NO hay POST/PATCH/DELETE ni cambio del mapa de topes de cuerpo (D2).

  GET /api/uony/estudio/elements/{element_id}/photos/{pos}   (pos 0..2; opcional ?variant=thumb)
    → 200 con los BYTES de la imagen (image/jpeg o image/png). CARD-SAFE (D3 / D-PROTECCIÓN): ni gs://, ni
      bucket, ni object name, ni generación, ni sha, ni project-id en cabeceras, cuerpo o URL. Content-Disposition
      inline con filename GENÉRICO.
    Autorización: dueño de SESIÓN (require_user + _active_user) + allowlist piloto creative_upload_pilot_user_ids
      (D8, fail-closed 403), por simetría con la subida.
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
      If-None-Match → 304 DESPUÉS de autorizar. Exige el carve-out del no-store en main.py (setdefault), C-CARVE.
    ?variant=thumb (D7/C-THUMB/A1): Pillow reescala en RAM sobre el búfer YA verificado, con guarda anti-bomba
      (DecompressionBombWarning=error + tope de píxeles 25M aplicado TAMBIÉN a PNG + allowlist de formato + único
      frame). A1 (RAM acotada en la Lambda ante una rejilla de portadas en paralelo): JPEG usa draft() para
      DECODIFICAR ya reducido; PNG (sin draft) lleva un tope de píxeles más bajo para acotar el decodificado
      completo. La imagen completa NO pasa por Pillow.
    A2 (sin serializar N peticiones ni N POST de token): la txn con FOR UPDATE de la fila del usuario se SUELTA
      ANTES de pedir el token (ya no se retiene durante la red), y el access token se cachea POR USUARIO en RAM
      con un TTL conservador (< 3600 s de Google) — nunca en disco ni en logs; se re-valida la conexión en CADA
      petición (409 antes de usar la caché) y se olvida la entrada si la descarga falla. Esta FASE 1 es propia de
      la LECTURA (no reusa preparar_subida, que no se puede tocar: C5/subida) pero mantiene las MISMAS
      comprobaciones y el MISMO orden, con mensajes de LECTURA.
    Errores {"error","message"} genéricos, sin encadenar la causa (from None): 404 element_not_found /
      404 photo_not_found / 409 cloud_not_ready / 403 pilot_only / 503 photo_unavailable. Nunca 500 crudo.
"""
from __future__ import annotations

import hashlib
import hmac
import threading
import time
import warnings
from io import BytesIO
from uuid import UUID

import requests
from cryptography.fernet import Fernet
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response
from PIL import Image, UnidentifiedImageError
from starlette.concurrency import run_in_threadpool

from .creative_clips_only_live_provider import ClipsOnlyIdentity
from .creative_clips_only_token_provider import ClipsOnlyTokenError, clips_only_token_provider
from .creative_estudio_upload_phases import cerrar_sesion, connection_row
from .creative_generation_ledger import _active_user
from .creative_media_inspection import MAX_IMAGE_PIXELS
from .creative_storage_contracts import StorageReceipt
from .creative_storage_transport import StorageTransportError, download_verified
from .google_cloud_provider import CloudError
from .onboarding import require_user

RUTA = "/api/uony/estudio/elements/{element_id}/photos/{pos}"
MAX_POS = 2  # posiciones 0..2 (hasta 3 fotos por elemento)
THUMB_LADO = 512  # lado máximo de la miniatura en px
# A1: tope de píxeles para el decodificado del PNG (sin draft) → acota la RAM del camino thumb. El JPEG usa
# draft() y no necesita bajar de 25M. Un PNG por encima de esto NO genera miniatura (503); la imagen completa
# (que no decodifica) sigue sirviéndose.
THUMB_PNG_MAX_PIXELS = 12_000_000
CACHE = "private, max-age=86400, immutable"
_ETAG_DOMINIO = b"uonify/estudio/elemento-foto/etag/v1"
_MIMES = {"image/jpeg": ("jpg", "JPEG"), "image/png": ("png", "PNG")}

# A2: caché de access token POR (USUARIO, PROYECTO de la conexión), SOLO en RAM (nunca disco ni logs). TTL
# conservador bajo los ~3600 s de Google. Se re-valida la conexión del cliente en CADA petición antes de usarla
# (el 409 por conexión no lista ocurre ANTES de mirar la caché), y se olvida la entrada si la descarga o la
# obtención del token fallan, así que una revocación o caducidad no sirve bytes con un token muerto. Indexar por
# PROYECTO además del usuario (nota (a) de REA): una reconexión a OTRO proyecto dentro del TTL nunca reutiliza el
# token del proyecto viejo, porque la clave de caché cambia con el project_id de la conexión vigente.
_TOKEN_TTL = 3000.0
_tokens: dict[tuple[str, str], tuple[str, float]] = {}
_tokens_lock = threading.Lock()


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
    """C-THUMB + A1: sobre el búfer YA verificado (sha256). Guarda anti-bomba + tope de píxeles 25M (incl. PNG) +
    allowlist de formato + único frame ANTES de decodificar. A1: JPEG decodifica ya reducido con draft(); PNG
    (sin draft) con tope de píxeles más bajo para acotar la RAM. Fallo → 503, nunca 500 ni bytes sin reescalar."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(data)) as img:
                if img.format != pil_format or getattr(img, "n_frames", 1) != 1:
                    raise ValueError("formato o framing no admitido para miniatura")
                ancho, alto = img.size  # cabecera, sin decodificar
                if ancho * alto > MAX_IMAGE_PIXELS:  # tope de PÍXELES (C-THUMB), también para PNG
                    raise ValueError("imagen demasiado grande para miniatura")
                if pil_format == "JPEG":
                    # A1: el decodificador JPEG escala a potencia de 2 ≥ objetivo → decodifica ya reducido.
                    img.draft("RGB", (THUMB_LADO * 2, THUMB_LADO * 2))
                elif ancho * alto > THUMB_PNG_MAX_PIXELS:  # A1: PNG sin draft → acota la RAM del decodificado
                    raise ValueError("PNG demasiado grande para miniatura")
                img.thumbnail((THUMB_LADO, THUMB_LADO))  # carga (ya reducida en JPEG) y reescala
                salida = BytesIO()
                if pil_format == "JPEG":
                    img.convert("RGB").save(salida, format="JPEG", quality=82, optimize=True)
                else:
                    img.save(salida, format="PNG", optimize=True)
                return salida.getvalue()
    except (ValueError, OSError, UnidentifiedImageError,
            Image.DecompressionBombWarning, Image.DecompressionBombError):
        # DecompressionBombError (nit (a) de REA): Pillow lo lanza DIRECTAMENTE al superar el tope duro
        # (2x), sin pasar por el warning; defensa a futuro aunque los pre-chequeos de píxeles ya acoten.
        _fallar(503, "photo_unavailable", "No se pudo mostrar la foto ahora. Reinténtalo.")


def routes(settings, database, cloud):
    router = APIRouter()
    cipher = Fernet(settings.encryption_key)

    def _resolver(c, owner, destino: dict, element_id: str, pos: int) -> None:
        """Corre DENTRO de la txn corta (tras pilot + conexión Cloud). Resuelve la foto SIEMPRE por el user_id
        del dueño de sesión; fail-closed 404. Deja el recibo listo en `destino`."""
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

    def _token(clave: tuple[str, str], identidad, row: dict) -> str:
        """A2: devuelve el access token desde la caché en RAM (indexada por (usuario, proyecto)), o lo pide a
        Google y lo cachea. La petición ocurre FUERA de la txn (sin lock de BD retenido durante la red)."""
        ahora = time.monotonic()
        with _tokens_lock:
            guardado = _tokens.get(clave)
            if guardado and guardado[1] > ahora:
                return guardado[0]
        token = clips_only_token_provider(
            connection_loader=lambda _id: row, cipher=cipher, cloud=cloud)(identidad)
        with _tokens_lock:
            _tokens[clave] = (token, time.monotonic() + _TOKEN_TTL)
        return token

    def _olvidar_token(clave: tuple[str, str]) -> None:
        with _tokens_lock:
            _tokens.pop(clave, None)

    def _preparar(request, element_id: str, pos: int, destino: dict) -> str:
        """FASE 1 de LECTURA: txn CORTA (require_user + pilot + conexión + resolución) que se SUELTA antes de
        pedir el token (A2). Mismas comprobaciones y orden que la subida, con mensajes de LECTURA. Devuelve el
        token PATH A. Lanza 401/403/404/409/503; nunca 500 crudo."""
        with database.connect() as c:
            owner = require_user(c, request)
            if str(owner["id"]) not in getattr(settings, "creative_upload_pilot_user_ids", ()):
                _fallar(403, "pilot_only", "La función no está disponible para tu cuenta.")
            try:
                row = connection_row(c, owner)  # valida connected + ready + scope (como la voz/subida)
            except HTTPException:
                _fallar(409, "cloud_not_ready", "Conecta tu Google Cloud para ver tus fotos.")
            _resolver(c, owner, destino, element_id, pos)
            owner_id = str(owner["id"])
            identidad = ClipsOnlyIdentity(
                user_id=owner_id, google_subject=owner["google_subject"], project_id=row["project_id"])
            clave = (owner_id, str(row["project_id"]))  # nota (a): caché por (usuario, proyecto de la conexión)
            row_snapshot = dict(row)
        destino["clave_token"] = clave
        # Conexión y FOR UPDATE ya SOLTADOS: ahora sí la red para el token (o caché). Si falla la obtención
        # del token (incluido invalid_grant → reauthorize), se OLVIDA el token cacheado de (usuario, proyecto):
        # no queremos servir bytes con un token muerto en la siguiente petición.
        try:
            return _token(clave, identidad, row_snapshot)
        except ClipsOnlyTokenError:
            _olvidar_token(clave)
            _fallar(503, "photo_unavailable", "No se pudo mostrar la foto ahora. Reinténtalo.")
        except CloudError as error:
            _olvidar_token(clave)
            if error.code == "reauthorize":
                _fallar(409, "cloud_not_ready", "Conecta tu Google Cloud para ver tus fotos.")
            _fallar(503, "photo_unavailable", "No se pudo mostrar la foto ahora. Reinténtalo.")

    def _servir(request, element_id: str, pos: int, variant: str | None):
        destino: dict = {}
        token = _preparar(request, element_id, pos, destino)
        es_thumb = variant == "thumb"
        etag = _etag(settings, destino["input_id"], destino["receipt"].generation,
                     "thumb" if es_thumb else "full")
        cabeceras = {"Cache-Control": CACHE, "ETag": etag}
        if _if_none_match_casa(request.headers.get("if-none-match"), etag):
            return Response(status_code=304, headers=cabeceras)
        session = requests.Session()
        try:
            data = download_verified(destino["receipt"], token, session)
        except (StorageTransportError, ValueError):
            _olvidar_token(destino["clave_token"])  # un token muerto no se reutiliza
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
