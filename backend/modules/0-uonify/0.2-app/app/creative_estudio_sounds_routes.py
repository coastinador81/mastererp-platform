"""Rutas de Voces y Músicas de Estudio (ver creative_estudio_sounds.py).

  GET    /api/uony/estudio/sounds                     → {sounds: [...]}
  GET    /api/uony/estudio/sounds/library             → {voices: [...]} voces de la cuenta en uso, para elegir
  POST   /api/uony/estudio/sounds/voices              {name, voiceId} → 201 {sound}
  POST   /api/uony/estudio/sounds/voices/clone        multipart: name, rights=true, description?, files ×1-5 → 201
  POST   /api/uony/estudio/sounds/music               {name, quoteId} (música lista del cliente) → 201 {sound}
  PATCH  /api/uony/estudio/sounds/{id}                {name} → {sound}
  DELETE /api/uony/estudio/sounds/{id}                → {id, deleted}; un clonado se borra también de la cuenta
  PUT    /api/uony/estudio/sounds/characters/{elementId} {soundId|null} → la voz de ese Personaje

Las llamadas a ElevenLabs se hacen SIN conexión a la base abierta. Errores {error, message} en español llano.
"""
from __future__ import annotations

from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile

from . import creative_estudio_sounds as sounds
from . import elevenlabs_api as api
from .creative_estudio_project_edit import ready_piece
from .creative_estudio_projects import ProjectError
from .creative_generation_ledger import _active_user
from .elevenlabs_connection import NoElevenLabs, account_key
from .elevenlabs_connection import ensure_schema as ensure_connection_schema
from .onboarding import require_user
from .security import require_origin

RUTA = '/api/uony/estudio/sounds'


def _fail(status: int, code: str, message: str):
    raise HTTPException(status, detail={'error': code, 'message': message}) from None


def _provider(error: api.ElevenLabsError):
    status = {401: 503, 403: 503, 429: 429, 404: 404}.get(error.status, 502)
    message = str(error) if error.status in (404, 429) else 'No he podido hablar con el servicio de voz. Inténtalo en un momento.'
    _fail(status, error.code, message)


async def _json(request: Request) -> dict:
    try:
        body = await request.json()
    except ValueError:
        body = None
    if not isinstance(body, dict):
        _fail(422, 'sound_invalid', 'Petición no válida.')
    return body


def routes(settings, database):
    router = APIRouter()

    def _ensure():
        ensure_connection_schema(database)
        sounds.ensure_schema(database)

    def _with_user(request: Request, action):
        _ensure()
        try:
            with database.connect() as c:
                user = _active_user(c, require_user(c, request))
                return action(c, str(user['id']), user)
        except sounds.SoundError as error:
            _fail(error.status, error.code, error.message)
        except ProjectError as error:
            _fail(error.status, error.code, error.message)

    def _key(request: Request) -> tuple[str, str, str]:
        def action(c, user_id, _user):
            try:
                mode, key = account_key(c, settings, user_id)
            except NoElevenLabs:
                _fail(503, 'voices_unavailable', 'Las voces con IA aún no están disponibles aquí.')
            return user_id, mode, key
        return _with_user(request, action)

    @router.get(RUTA)
    def listar(request: Request):
        return {'sounds': _with_user(request, lambda c, uid, _u: sounds.list_sounds(c, uid))}

    @router.get(RUTA + '/library')
    def biblioteca(request: Request):
        _uid, _mode, key = _key(request)
        try:
            return {'voices': [voice.public() for voice in api.voices(key)]}
        except api.ElevenLabsError as error:
            _provider(error)

    @router.post(RUTA + '/voices')
    async def elegir_voz(request: Request):
        require_origin(request, settings.origin)
        body = await _json(request)
        try:
            name = sounds.clean_name(body.get('name'))
        except sounds.SoundError as error:
            _fail(error.status, error.code, error.message)
        user_id, mode, key = await run_in_threadpool(_key, request)
        try:
            voice = await run_in_threadpool(api.voice, key, body.get('voiceId'))
        except api.ElevenLabsError as error:
            _provider(error)
        sound = await run_in_threadpool(_with_user, request, lambda c, uid, _u: sounds.insert_voice(
            c, uid, sound_id=uuid4(), name=name, source='library', account_mode=mode, voice_id=voice.voice_id,
            description=voice.description))
        return JSONResponse({'sound': sound}, status_code=201)

    @router.post(RUTA + '/voices/clone')
    async def clonar_voz(request: Request):
        require_origin(request, settings.origin)
        try:
            form = await request.form(max_files=sounds.MAX_SAMPLES + 1, max_fields=8)
        except Exception:
            _fail(422, 'sound_invalid', 'Sube de 1 a 5 audios con la voz.')
        try:
            try:
                name = sounds.clean_name(form.get('name'))
            except sounds.SoundError as error:
                _fail(error.status, error.code, error.message)
            if form.get('rights') != 'true':
                _fail(422, 'rights_required', 'Confirma que tienes los derechos de esta voz para clonarla.')
            description = form.get('description') if isinstance(form.get('description'), str) else ''
            parts = form.getlist('files')
            if not 1 <= len(parts) <= sounds.MAX_SAMPLES or not all(isinstance(p, UploadFile) for p in parts):
                _fail(422, 'sound_invalid', 'Sube de 1 a 5 audios con la voz.')
            samples = []
            for index, part in enumerate(parts):
                data = await part.read(sounds.MAX_SAMPLE_BYTES + 1)
                if len(data) > sounds.MAX_SAMPLE_BYTES:
                    _fail(413, 'upload_too_large', 'Cada audio puede ocupar como máximo 10 MB.')
                mime = (part.content_type or '').split(';')[0].strip().lower()
                if not sounds.audio_sample_ok(mime, data):
                    _fail(400, 'upload_rejected', 'Solo se admiten audios MP3, WAV, M4A, OGG, WEBM o FLAC.')
                samples.append((f'muestra-{index + 1}', data, mime))
        finally:
            await form.close()
        user_id, mode, key = await run_in_threadpool(_key, request)
        # El nombre se comprueba antes de gastar un hueco de voz en la cuenta.
        await run_in_threadpool(_with_user, request, lambda c, uid, _u: sounds.name_free(c, uid, name))
        try:
            voice_id = await run_in_threadpool(api.clone_voice, key, f'Uonify · {name}'[:100], samples, description[:200])
        except api.ElevenLabsError as error:
            _provider(error)
        try:
            sound = await run_in_threadpool(_with_user, request, lambda c, uid, _u: sounds.insert_voice(
                c, uid, sound_id=uuid4(), name=name, source='clone', account_mode=mode, voice_id=voice_id,
                description=description, rights=True))
        except Exception:
            try:  # Sin registro no hay quien la use: se quita de la cuenta.
                await run_in_threadpool(api.delete_voice, key, voice_id)
            except api.ElevenLabsError:
                pass
            raise
        return JSONResponse({'sound': sound}, status_code=201)

    @router.post(RUTA + '/music')
    async def guardar_musica(request: Request):
        require_origin(request, settings.origin)
        body = await _json(request)

        def action(c, uid, user):
            name = sounds.clean_name(body.get('name'))
            piece = ready_piece(c, user, body.get('quoteId'))
            if piece['kind'] != 'music':
                raise sounds.SoundError(422, 'piece_invalid', 'Esa pieza no es una música.')
            return sounds.insert_music(c, uid, sound_id=uuid4(), name=name, quote_id=piece['quoteId'],
                                       description=body.get('description') if isinstance(body.get('description'), str) else '')
        return JSONResponse({'sound': await run_in_threadpool(_with_user, request, action)}, status_code=201)

    @router.patch(RUTA + '/{sound_id}')
    async def renombrar(sound_id: str, request: Request):
        require_origin(request, settings.origin)
        body = await _json(request)
        if set(body) != {'name'}:
            _fail(422, 'sound_invalid', 'Petición no válida.')
        return {'sound': await run_in_threadpool(_with_user, request, lambda c, uid, _u: sounds.rename(
            c, uid, sound_id, sounds.clean_name(body['name'])))}

    @router.delete(RUTA + '/{sound_id}')
    def borrar(sound_id: str, request: Request):
        require_origin(request, settings.origin)
        row = _with_user(request, lambda c, uid, _u: sounds.delete(c, uid, sound_id))
        if row['source'] == 'clone':
            try:
                mode_key = _key(request)
                if mode_key[1] == row['account_mode']:
                    api.delete_voice(mode_key[2], row['provider_voice_id'])
            except (api.ElevenLabsError, HTTPException):
                pass  # La voz ya no se usa en Uonify; si queda en la cuenta, no molesta.
        return {'id': str(row['id']), 'deleted': True}

    @router.put(RUTA + '/characters/{element_id}')
    async def voz_de_personaje(element_id: str, request: Request):
        require_origin(request, settings.origin)
        body = await _json(request)
        if set(body) != {'soundId'}:
            _fail(422, 'sound_invalid', 'Petición no válida.')

        def action(c, uid, _u):
            sounds.set_character_voice(c, uid, element_id, body['soundId'])
            return sounds.character_voices(c, uid).get(element_id)
        return {'voice': await run_in_threadpool(_with_user, request, action)}

    return router
