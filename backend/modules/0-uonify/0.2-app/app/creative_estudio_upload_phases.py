"""Fases compartidas de la SUBIDA de fotos del Estudio al GCS del cliente (/uploads y Elementos, 05-12).

Extraído de creative_clips_only_upload_route SIN cambiar su comportamiento (condición C5 del Consultor, 05-12):
mismas comprobaciones, en el mismo orden, con los mismos códigos y mensajes.

FASE 1 (txn CORTA): require_user (dueño de SESIÓN, nunca del cuerpo) + allowlist piloto
creative_upload_pilot_user_ids (fail-closed por ausencia) + conexión Cloud del cliente validada (connected +
project_check.ready + scope cloud-platform + google_subject) + bucket de ENTRADA del allowlist de config + token
PATH A (OAuth del CLIENTE). La conexión (y el FOR UPDATE de users) se SUELTA al salir, ANTES de la subida GCS
lenta: ninguna conexión a la base retenida durante la red.

FASE 2/3 las compone cada ruta (upload_clip_input + su registro): aquí solo el cierre de la sesión HTTP y el tope
por foto, que comparten ambas.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from fastapi import HTTPException

from .creative_clips_only_bucket import clips_only_output_bucket
from .creative_clips_only_live_provider import ClipsOnlyIdentity
from .creative_clips_only_token_provider import clips_only_token_provider
from .google_cloud_provider import SCOPE
from .onboarding import require_user

MAX_FOTO_BYTES = 10 * 1024 * 1024


@dataclass(frozen=True)
class SubidaPreparada:
    """Resultado de la FASE 1. Vive solo en el servidor: nunca se devuelve al navegador."""
    owner_id: str
    bucket: str
    token: str
    ubicacion: str


def connection_row(c, owner):
    """Conexión Cloud del cliente validada (como la voz; sin el plan, que no existe al subir)."""
    row = c.execute(
        """SELECT google_subject,project_id,status,project_check,refresh_encrypted,scope
           FROM google_cloud_connections WHERE user_id=%s""",
        (owner["id"],)).fetchone()
    checks = row.get("project_check") if row else None
    if (not row or row["google_subject"] != owner.get("google_subject")
            or row["status"] != "connected" or not isinstance(checks, dict)
            or checks.get("ready") is not True
            or SCOPE not in (row.get("scope") or "").split()):
        raise HTTPException(409, detail={"error": "cloud_not_ready",
                                         "message": "Conecta tu Google Cloud para subir."})
    return row


def preparar_subida(*, settings, database, cloud, cipher, request,
                    comprobar: Callable[[object, dict], None] | None = None) -> SubidaPreparada:
    """FASE 1 en una txn corta que se suelta al volver. `comprobar(c, owner)` (opcional) corre en la misma
    txn tras validar la conexión: Elementos lo usa para el pre-chequeo de nombre repetido sin subir nada.
    Lanza HTTPException 401/403/409/503 igual que la ruta /uploads de siempre; un fallo del token se
    propaga tal cual (cada ruta decide cómo traducirlo)."""
    with database.connect() as c:
        owner = require_user(c, request)
        # Candado c2 (REA, CONDICIÓN-AHORA): allowlist por-usuario de la subida; fail-closed por
        # ausencia (getattr → ()), patrón voz. El roster (quién) es decisión del dueño.
        if str(owner["id"]) not in getattr(settings, "creative_upload_pilot_user_ids", ()):
            raise HTTPException(403, detail={"error": "pilot_only",
                                             "message": "La subida no está disponible para tu cuenta."})
        row = connection_row(c, owner)
        bucket = clips_only_output_bucket(settings, google_project=row["project_id"])
        if not bucket:
            raise HTTPException(503, detail={"error": "upload_unavailable",
                                             "message": "La subida no está disponible ahora."})
        if comprobar is not None:
            comprobar(c, owner)
        owner_id = str(owner["id"])
        identity = ClipsOnlyIdentity(
            user_id=owner_id, google_subject=owner["google_subject"],
            project_id=row["project_id"])
        token = clips_only_token_provider(
            connection_loader=lambda _id: dict(row), cipher=cipher, cloud=cloud)(identity)
    return SubidaPreparada(owner_id=owner_id, bucket=bucket, token=token,
                           ubicacion=getattr(settings, "creative_output_location", ""))


def cerrar_sesion(session) -> None:
    """Cierra la sesión HTTP de la FASE 2 si se puede (las falsas de las pruebas no siempre tienen close)."""
    close = getattr(session, "close", None)
    if callable(close):
        close()
