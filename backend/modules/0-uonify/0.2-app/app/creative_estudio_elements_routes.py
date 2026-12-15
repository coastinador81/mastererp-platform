"""Estudio paso 4.1 «Elementos» (05-12): VER y CREAR elementos con 1-3 fotos subidas. Sin gasto de modelo.

Veredicto Consultor CONSULTOR-ELEMENTOS-4-1-20261205 (APROBADO CON CONDICIONES C1-C7):
  * GET  /api/uony/estudio/elements → {"elements":[{id,type,name,photoCount}]} por nombre, solo del dueño de
    SESIÓN. CARD-SAFE (D-PROTECCIÓN): ni rutas, ni gs://, ni hashes, ni generaciones, ni URLs.
  * POST /api/uony/estudio/elements (multipart: type, name, files ×1-3) → 201 {"element":{...}}.
    Validación fail-closed ANTES de abrir conexión o subir (tipo, nombre 1-120, 1-3 fotos, JPG/PNG, 10 MiB por
    foto con 413 explícito, fotos byte-idénticas → 409). FASE 1 compartida con /uploads (helper). FASE 2: cada
    foto en serie con upload_clip_input SIN conexión a la base retenida; el recorder solo ANOTA el recibo.
    FASE 3: UNA txn todo-o-nada (C4) que registra cada input (origin 'upload', kind 'image') con el id EFECTIVO
    devuelto (C2, dedupe), rechaza dos fotos con el mismo id efectivo (C3), re-chequea el nombre (C6,
    best-effort, sin UNIQUE en la base) e inserta el elemento GLOBAL (uonify_project_id NULL, sin voz,
    is_real_person=false: C7) y sus referencias en orden 0..n-1.
  * El tope de cuerpo de ≈32 MiB de esta ruta exacta vive en el middleware de main.py (C1).
Errores con {"error","message"} genéricos, en español llano y sin encadenar causas (`from None`).
"""
from __future__ import annotations

import hashlib
from uuid import UUID, uuid4

import requests
from cryptography.fernet import Fernet
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile

from .creative_clips_only_owned_input import (ClipsOnlyOwnedInputError,
                                              clips_only_record_owned_input)
from .creative_clips_only_token_provider import ClipsOnlyTokenError
from .creative_clips_only_uploader import ClipsOnlyUploadError, upload_clip_input
from .creative_estudio_upload_phases import MAX_FOTO_BYTES, cerrar_sesion, preparar_subida
from .creative_generation_ledger import _active_user
from .creative_media_limits import VOICES
from .creative_storage_transport import StorageTransportError
from .google_cloud_provider import CloudError
from .onboarding import require_user
from .security import require_origin

RUTA = "/api/uony/estudio/elements"
# 11-12-2026 (dueño): Estilo retirado; la luz, el ángulo y la cámara van en la indicación de cada plano.
TIPOS = ("character", "product", "place")
MAX_NOMBRE = 120
MAX_FOTOS = 3
# Firma mínima por tipo admitido: el tipo declarado por el navegador debe casar con los bytes.
_FIRMAS = {"image/jpeg": b"\xff\xd8\xff", "image/png": b"\x89PNG\r\n\x1a\n"}
_FALLOS_SUBIDA = (ClipsOnlyUploadError, ClipsOnlyOwnedInputError, StorageTransportError, ValueError,
                  requests.RequestException)


def _fallar(status: int, code: str, message: str):
    # `from None` (BAJO-1 de REA): si se llama dentro de un except, la causa (que puede llevar una URL firmada
    # o una ruta gs://) no se encadena al traceback de los registros.
    raise HTTPException(status, detail={"error": code, "message": message}) from None


def _invalido(message: str):
    _fallar(422, "element_invalid", message)


def _nombre_ocupado(c, owner_id: str, nombre: str) -> bool:
    """Pre-chequeo de aplicación (C6): best-effort, la base no tiene UNIQUE(user_id, nombre)."""
    return c.execute(
        """SELECT 1 FROM creative_elements
           WHERE user_id=%s AND lower(btrim(name))=lower(btrim(%s)) LIMIT 1""",
        (owner_id, nombre)).fetchone() is not None


def _nombre_libre(c, owner_id: str, nombre: str) -> None:
    if _nombre_ocupado(c, owner_id, nombre):
        _fallar(409, "element_name_taken", "Ya tienes un elemento con ese nombre.")


def _exigir_imagen_vigente(c, owner_id: str, input_id: str) -> None:
    """El id EFECTIVO puede ser una fila ya propia (dedupe): debe seguir siendo una imagen 'allowed'."""
    row = c.execute(
        """SELECT kind,authorization_state FROM creative_owned_inputs
           WHERE user_id=%s AND id=%s""", (owner_id, input_id)).fetchone()
    if not row or row["kind"] != "image" or row["authorization_state"] != "allowed":
        _fallar(400, "upload_rejected", "No se pudo usar una de las fotos.")


async def _leer_peticion(request: Request):
    """Lee y valida el multipart ANTES de abrir conexión o subir nada. Devuelve (tipo, nombre, fotos)."""
    try:
        form = await request.form(max_files=MAX_FOTOS + 1, max_fields=8)
    except Exception:
        _invalido("Añade de 1 a 3 fotos JPG o PNG.")
    try:
        tipo, nombre, partes = form.get("type"), form.get("name"), form.getlist("files")
        if not isinstance(tipo, str) or tipo not in TIPOS:
            _invalido("Elige un tipo de elemento válido.")
        nombre = nombre.strip() if isinstance(nombre, str) else ""
        if not 1 <= len(nombre) <= MAX_NOMBRE or not nombre.isprintable():
            _invalido("Escribe un nombre de 1 a 120 caracteres.")
        if not 1 <= len(partes) <= MAX_FOTOS or not all(isinstance(p, UploadFile) for p in partes):
            _invalido("Añade de 1 a 3 fotos.")
        fotos = []
        for parte in partes:
            data = await parte.read(MAX_FOTO_BYTES + 1)
            if len(data) > MAX_FOTO_BYTES:
                _fallar(413, "upload_too_large", "Cada foto puede ocupar como máximo 10 MB.")
            mime = parte.content_type or ""
            firma = _FIRMAS.get(mime)
            if firma is None or not data.startswith(firma):
                _fallar(400, "upload_rejected", "Solo se admiten fotos JPG o PNG.")
            fotos.append((mime, data))
    finally:
        await form.close()
    # C3 en origen: dos fotos byte-idénticas resolverían al mismo input; se rechaza sin subir nada.
    if len({hashlib.sha256(data).digest() for _mime, data in fotos}) != len(fotos):
        _fallar(409, "element_duplicate_photos", "Has añadido la misma foto más de una vez.")
    return tipo, nombre, fotos


def routes(settings, database, cloud):
    router = APIRouter()
    cipher = Fernet(settings.encryption_key)

    def _subir(fase, fotos):
        """FASE 2: sube cada foto EN SERIE sin conexión a la base. El recorder solo anota el recibo
        verificado: el registro va todo junto en la FASE 3 (C4)."""
        recibos = []

        def _anotar(*, owner_id, asset_id, receipt):
            recibos.append((asset_id, receipt))
            return asset_id

        session = requests.Session()
        try:
            for mime, data in fotos:
                upload_clip_input(owner_id=fase.owner_id, mime_type=mime, data=data, bucket=fase.bucket,
                                  token=fase.token, session=session, expected_location=fase.ubicacion,
                                  asset_recorder=_anotar)
        except _FALLOS_SUBIDA:
            _fallar(400, "upload_rejected", "No se pudo subir una de las fotos.")
        finally:
            cerrar_sesion(session)
        if len(recibos) != len(fotos):
            _fallar(400, "upload_rejected", "No se pudo subir una de las fotos.")
        return recibos

    def _registrar(owner_id, tipo, nombre, recibos):
        """FASE 3: UNA txn corta todo-o-nada. Cualquier rechazo revierte los inputs de esta txn; los objetos
        GCS ya subidos quedan huérfanos inofensivos (dedupe por sha256 al reintentar)."""
        with database.connect() as c:
            with c.transaction():
                efectivos = []
                for asset_id, receipt in recibos:
                    try:
                        efectivo = clips_only_record_owned_input(
                            c, owner_id=owner_id, asset_id=asset_id, receipt=receipt,
                            origin="upload", kind="image")
                    except ClipsOnlyOwnedInputError:
                        _fallar(400, "upload_rejected", "No se pudo guardar una de las fotos.")
                    _exigir_imagen_vigente(c, owner_id, efectivo)
                    efectivos.append(efectivo)
                if len(set(efectivos)) != len(efectivos):
                    _fallar(409, "element_duplicate_photos", "Has añadido la misma foto más de una vez.")
                _nombre_libre(c, owner_id, nombre)
                element_id = str(uuid4())
                c.execute(
                    """INSERT INTO creative_elements
                       (user_id,id,uonify_project_id,type,name,voice_prebuilt_id,is_real_person,
                        consent_input_id)
                       VALUES (%s,%s,NULL,%s,%s,NULL,false,NULL)""",
                    (owner_id, element_id, tipo, nombre))
                for posicion, input_id in enumerate(efectivos):
                    c.execute(
                        """INSERT INTO creative_element_references (user_id,element_id,position,input_id)
                           VALUES (%s,%s,%s,%s)""",
                        (owner_id, element_id, posicion, input_id))
        return {"id": element_id, "type": tipo, "name": nombre, "photoCount": len(efectivos)}

    def _comprobar_alta(c, owner, nombre):
        # Mismo acceso que el listado (cuenta activa, misma identidad Google y acceso vigente) ANTES de subir:
        # quien no podría ver sus elementos tampoco los crea. Después, el nombre libre (best-effort, C6).
        _active_user(c, owner)
        _nombre_libre(c, str(owner["id"]), nombre)

    def _crear(request, tipo, nombre, fotos):
        try:
            fase = preparar_subida(settings=settings, database=database, cloud=cloud, cipher=cipher,
                                   request=request,
                                   comprobar=lambda c, owner: _comprobar_alta(c, owner, nombre))
        except ClipsOnlyTokenError:
            _fallar(503, "upload_unavailable", "La subida no está disponible ahora.")
        except CloudError as error:
            # El refresco del token PATH A llama a Google: permiso retirado → reconectar; caída → reintentar.
            # Nunca un 500 crudo ni la causa interna al navegador.
            if error.code == "reauthorize":
                _fallar(409, "cloud_not_ready", "Conecta tu Google Cloud para subir.")
            _fallar(503, "upload_unavailable", "La subida no está disponible ahora.")
        recibos = _subir(fase, fotos)
        return _registrar(fase.owner_id, tipo, nombre, recibos)

    def _voz(row) -> dict:
        """Paso 5 (15-12-2026): la voz del Personaje (columna voice_prebuilt_id de la migración 140)."""
        voz = row.get("voice_prebuilt_id")
        return {"voice": voz} if row.get("type") == "character" and voz in VOICES else {}

    @router.get(RUTA)
    def listar(request: Request):
        with database.connect() as c:
            user = _active_user(c, require_user(c, request))
            rows = c.execute(
                """SELECT e.id,e.type,e.name,e.voice_prebuilt_id,count(r.input_id) AS photo_count
                   FROM creative_elements e
                   LEFT JOIN creative_element_references r
                     ON r.user_id=e.user_id AND r.element_id=e.id
                   WHERE e.user_id=%s
                   GROUP BY e.user_id,e.id,e.type,e.name,e.voice_prebuilt_id
                   ORDER BY e.name,e.id""", (user["id"],)).fetchall()
        return {"elements": [{"id": str(r["id"]), "type": r["type"], "name": r["name"],
                              "photoCount": int(r["photo_count"]), **_voz(r)} for r in rows]}

    @router.post(RUTA)
    async def crear(request: Request):
        require_origin(request, settings.origin)
        tipo, nombre, fotos = await _leer_peticion(request)
        elemento = await run_in_threadpool(_crear, request, tipo, nombre, fotos)
        return JSONResponse({"element": elemento}, status_code=201)

    # Boceto v3 (11-12-2026): cada elemento se puede renombrar, cambiar de tipo y borrar. Borrar quita el elemento y
    # su lista de fotos; las fotos siguen siendo del cliente (las piezas ya creadas no cambian).
    def _elemento_propio(c, owner_id: str, element_id: str):
        try:
            eid = str(UUID(element_id))
        except (ValueError, TypeError):
            _fallar(404, "element_not_found", "Ese elemento no existe.")
        row = c.execute("SELECT id,type,name,voice_prebuilt_id FROM creative_elements WHERE user_id=%s AND id=%s",
                        (owner_id, eid)).fetchone()
        if not row:
            _fallar(404, "element_not_found", "Ese elemento no existe.")
        return row

    @router.delete(RUTA + "/{element_id}")
    def borrar(element_id: str, request: Request):
        require_origin(request, settings.origin)
        with database.connect() as c:
            user = _active_user(c, require_user(c, request))
            owner_id = str(user["id"])
            row = _elemento_propio(c, owner_id, element_id)
            c.execute("DELETE FROM creative_element_references WHERE user_id=%s AND element_id=%s",
                      (owner_id, row["id"]))
            c.execute("DELETE FROM creative_elements WHERE user_id=%s AND id=%s", (owner_id, row["id"]))
        return {"id": str(row["id"]), "deleted": True}

    @router.patch(RUTA + "/{element_id}")
    async def editar(element_id: str, request: Request):
        require_origin(request, settings.origin)
        try:
            body = await request.json()
        except ValueError:
            _invalido("Petición no válida.")
        if not isinstance(body, dict) or not body or not set(body) <= {"name", "type", "voice"}:
            _invalido("Petición no válida.")
        tipo, nombre = body.get("type"), body.get("name")
        # Paso 5 (15-12-2026): voz del Personaje (Kore, Aoede, Charon o Puck); null la quita.
        cambia_voz, voz = "voice" in body, body.get("voice")
        if cambia_voz and voz is not None and voz not in VOICES:
            _invalido("Elige una de las voces: Kore, Aoede, Charon o Puck.")
        if tipo is not None and tipo not in TIPOS:
            _invalido("Elige Personaje, Producto u objeto o Lugar.")
        if nombre is not None:
            if not isinstance(nombre, str) or not nombre.strip() or len(nombre.strip()) > MAX_NOMBRE:
                _invalido("Escribe un nombre de 1 a 120 caracteres.")
            nombre = nombre.strip()

        def _guardar():
            with database.connect() as c:
                user = _active_user(c, require_user(c, request))
                owner_id = str(user["id"])
                row = _elemento_propio(c, owner_id, element_id)
                if nombre is not None and nombre.lower() != row["name"].strip().lower():
                    _nombre_libre(c, owner_id, nombre)
                nuevo_nombre, nuevo_tipo = nombre or row["name"], tipo or row["type"]
                # Solo un Personaje lleva voz (CHECK de la migración 140): al dejar de serlo, se quita.
                nueva_voz = (voz if cambia_voz else row.get("voice_prebuilt_id")) if nuevo_tipo == "character" else None
                c.execute("UPDATE creative_elements SET name=%s,type=%s,voice_prebuilt_id=%s WHERE user_id=%s AND id=%s",
                          (nuevo_nombre, nuevo_tipo, nueva_voz, owner_id, row["id"]))
                count = c.execute(
                    "SELECT count(*) AS n FROM creative_element_references WHERE user_id=%s AND element_id=%s",
                    (owner_id, row["id"])).fetchone()
            return {"id": str(row["id"]), "type": nuevo_tipo, "name": nuevo_nombre, "photoCount": int(count["n"]),
                    **_voz({"type": nuevo_tipo, "voice_prebuilt_id": nueva_voz})}

        return {"element": await run_in_threadpool(_guardar)}

    return router
