"""Conexión ElevenLabs en Nexus (18-12-2026, decisión del dueño).

Por defecto cada cliente usa la cuenta de Uonify (el coste va en el precio de la pieza). En Nexus puede conectar
SU cuenta pegando su clave de API: se comprueba contra ElevenLabs antes de guardarla, se guarda cifrada con la
clave Fernet del servidor y nunca se devuelve. Desde ese momento sus voces y clonados van a su cuenta.

  GET    /api/uony/nexus/elevenlabs   → {connection: {mode: 'uonify'|'own', ready, tier, creditsLeft, checkedAt}}
  PUT    /api/uony/nexus/elevenlabs   {apiKey} → la comprueba y la guarda (200) o 422 key_invalid
  DELETE /api/uony/nexus/elevenlabs   → vuelve a la cuenta de Uonify
  GET    /api/uony/nexus/elevenlabs/voices → {voices: [...]} de la cuenta en uso

La tabla la crea la API al primer uso (ensure_schema), como los proyectos de Estudio.
"""
from __future__ import annotations

from datetime import datetime, timezone

from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, HTTPException, Request
from starlette.concurrency import run_in_threadpool

from . import elevenlabs_api as api
from .creative_generation_ledger import _active_user
from .onboarding import require_user
from .security import require_origin

RUTA = '/api/uony/nexus/elevenlabs'
SCHEMA = """
CREATE TABLE IF NOT EXISTS uonify_elevenlabs_connections (
  user_id uuid PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
  key_cipher text NOT NULL,
  tier text NOT NULL DEFAULT '',
  checked_at timestamptz NOT NULL DEFAULT now(),
  created_at timestamptz NOT NULL DEFAULT now()
);
"""
_ready: set[str] = set()


def ensure_schema(database) -> None:
    key = repr(sorted((getattr(database, 'config', None) or {}).items()))
    if key in _ready:
        return
    with database.connect() as c:
        c.execute('SELECT pg_advisory_xact_lock(71072181)')
        c.execute(SCHEMA)
    _ready.add(key)


class NoElevenLabs(Exception):
    """Ni el cliente conectó su cuenta ni este servidor tiene la de Uonify."""


def account_key(c, settings, user_id) -> tuple[str, str]:
    """(modo, clave) con la que trabajar para este usuario: la suya si la conectó, si no la de Uonify."""
    row = c.execute('SELECT key_cipher FROM uonify_elevenlabs_connections WHERE user_id=%s',
                    (str(user_id),)).fetchone()
    if row:
        try:
            return 'own', Fernet(settings.encryption_key).decrypt(row['key_cipher'].encode()).decode()
        except (InvalidToken, ValueError):
            pass  # Clave ilegible (p. ej. rotación): se sigue con la de Uonify.
    key = api.uonify_key(settings.secrets_directory)
    if not key:
        raise NoElevenLabs()
    return 'uonify', key


def fail(status: int, code: str, message: str):
    raise HTTPException(status, detail={'error': code, 'message': message}) from None


def provider_fail(error: api.ElevenLabsError):
    status = {401: 422, 403: 422, 429: 429, 404: 404}.get(error.status, 502)
    fail(status, error.code, str(error))


def routes(settings, database):
    router = APIRouter()
    cipher = Fernet(settings.encryption_key)

    def _user_key(request: Request) -> tuple[str, str, dict | None]:
        ensure_schema(database)
        with database.connect() as c:
            user = _active_user(c, require_user(c, request))
            row = c.execute('SELECT tier, checked_at FROM uonify_elevenlabs_connections WHERE user_id=%s',
                            (str(user['id']),)).fetchone()
            try:
                mode, key = account_key(c, settings, user['id'])
            except NoElevenLabs:
                fail(503, 'elevenlabs_unavailable', 'La voz y la música con IA aún no están disponibles aquí.')
        return mode, key, row

    @router.get(RUTA)
    def estado(request: Request):
        mode, key, row = _user_key(request)
        try:
            plan = api.subscription(key)
            ready = True
        except api.ElevenLabsError:
            plan, ready = {'tier': row['tier'] if row else '', 'creditsLeft': None}, False
        return {'connection': {
            'mode': mode, 'ready': ready, 'tier': plan['tier'],
            # Los créditos de la cuenta de Uonify no se enseñan al cliente.
            'creditsLeft': plan['creditsLeft'] if mode == 'own' else None,
            'checkedAt': row['checked_at'].isoformat() if row and mode == 'own' else None}}

    @router.put(RUTA)
    async def conectar(request: Request):
        require_origin(request, settings.origin)
        try:
            body = await request.json()
        except ValueError:
            body = None
        key = body.get('apiKey') if isinstance(body, dict) and set(body) == {'apiKey'} else None
        key = key.strip() if isinstance(key, str) else ''
        if not key:
            fail(422, 'key_invalid', 'Pega la clave de API de tu cuenta de ElevenLabs.')
        try:
            plan = await run_in_threadpool(api.subscription, key)
            await run_in_threadpool(api.voices, key)  # Debe poder leer voces: si no, no sirve para Estudio.
        except api.ElevenLabsError as error:
            provider_fail(error)
        ensure_schema(database)
        with database.connect() as c:
            user = _active_user(c, require_user(c, request))
            c.execute(
                """INSERT INTO uonify_elevenlabs_connections (user_id,key_cipher,tier,checked_at)
                   VALUES (%s,%s,%s,%s)
                   ON CONFLICT (user_id) DO UPDATE SET key_cipher=EXCLUDED.key_cipher,tier=EXCLUDED.tier,
                     checked_at=EXCLUDED.checked_at""",
                (str(user['id']), cipher.encrypt(key.encode()).decode(), plan['tier'], datetime.now(timezone.utc)))
        return {'connection': {'mode': 'own', 'ready': True, 'tier': plan['tier'],
                               'creditsLeft': plan['creditsLeft'], 'checkedAt': datetime.now(timezone.utc).isoformat()}}

    @router.delete(RUTA)
    def desconectar(request: Request):
        require_origin(request, settings.origin)
        ensure_schema(database)
        with database.connect() as c:
            user = _active_user(c, require_user(c, request))
            c.execute('DELETE FROM uonify_elevenlabs_connections WHERE user_id=%s', (str(user['id']),))
        return {'connection': {'mode': 'uonify', 'ready': api.uonify_key(settings.secrets_directory) is not None,
                               'tier': '', 'creditsLeft': None, 'checkedAt': None}}

    @router.get(RUTA + '/voices')
    def voces(request: Request):
        _mode, key, _row = _user_key(request)
        try:
            return {'voices': [voice.public() for voice in api.voices(key)]}
        except api.ElevenLabsError as error:
            provider_fail(error)

    return router
