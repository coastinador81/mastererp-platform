"""Estudio · API de proyectos con escenas (dueño, 11-12-2026, boceto «Estudio v3»).

Contrato acordado con el hilo de pantalla «Dejar Estudio como el boceto v3»:
  GET    /api/uony/estudio/projects                       → {"projects":[cabecera]} (Biblioteca)
  POST   /api/uony/estudio/projects                       → 201 {"project":detalle} («Nuevo proyecto»)
  GET    /api/uony/estudio/projects/{id}                  → {"project":detalle}
  PATCH  /api/uony/estudio/projects/{id}                  → {"project":detalle} (title, productLabel, aspect, resolution)
  DELETE /api/uony/estudio/projects/{id}                  → 204 (las piezas siguen en la Biblioteca)
  POST   /api/uony/estudio/projects/{id}/scenes           → 201 («+ Escena»: title, direction, durationSec, elements, position)
  PATCH  /api/uony/estudio/projects/{id}/scenes/{sceneId} → {"project":detalle}
  DELETE /api/uony/estudio/projects/{id}/scenes/{sceneId} → {"project":detalle}
  POST   /api/uony/estudio/projects/{id}/scenes/reorder   → {"project":detalle} ({"sceneIds":[…]} con todas)
  POST   /api/uony/estudio/projects/{id}/scenes/{sceneId}/versions/{quoteId}/choose → {"project":detalle}
Paso 7 (15-12-2026, montaje de Uonify, sin coste):
  POST   /api/uony/estudio/projects/{id}/extend   → 201 {"project"} (Alargar: {"quoteId","title?"} pieza lista)
  PATCH  /api/uony/estudio/projects/{id}/audio    → {"project"} (Voz y música: voiceQuoteId/musicQuoteId o null)
  PATCH  …/scenes/{sceneId} con {"trim":{"inSec","outSec"}|null} → Recortar
  POST   /api/uony/estudio/projects/{id}/montage  → 201 {"montageId","project"} (Unir; se arranca con
         POST /api/uony/estudio/montages/{montageId}/start, como la tarjeta «Para montar»)
Nada de aquí cotiza ni gasta. Errores {"error","message"} en español llano.
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse, Response

from .creative_estudio_projects import (ProjectError, add_scene, choose_version, create_project, delete_project,
                                        delete_scene, ensure_schema, list_projects, project_detail, project_fields,
                                        reorder_scenes, scene_fields, update_project, update_scene)
from .creative_estudio_chat_notes import ensure_schema as ensure_notes_schema
from .creative_estudio_montage_tool import MontageStore
from .creative_estudio_project_edit import extend_with_piece, prepare_project_montage, set_audio
from .creative_generation_ledger import _active_user
from .onboarding import require_user
from .security import require_origin

RUTA = '/api/uony/estudio/projects'


async def _body(request: Request) -> dict:
    try:
        body = await request.json()
    except Exception:
        body = None
    if not isinstance(body, dict):
        raise HTTPException(422, detail={'error': 'project_invalid', 'message': 'La petición no es válida.'})
    return body


def routes(settings, database, store: MontageStore | None = None):
    router = APIRouter(prefix=RUTA)
    store = store or MontageStore()

    def run(request: Request, action, *, write=False):
        if write:
            require_origin(request, settings.origin)
        ensure_schema(database)
        ensure_notes_schema(database)
        try:
            with database.connect() as c:
                user = _active_user(c, require_user(c, request))
                return action(c, user)
        except ProjectError as error:
            raise HTTPException(error.status, detail={'error': error.code, 'message': error.message}) from None

    @router.get('')
    def listar(request: Request):
        return run(request, lambda c, user: {'projects': list_projects(c, user)})

    @router.post('')
    async def crear(request: Request):
        body = await _body(request)

        def action(c, user):
            uid = str(user['id'])
            scenes = body.get('scenes') or []
            if not isinstance(scenes, list):
                raise ProjectError(422, 'project_invalid', 'Las escenas no son válidas.')
            project_id = create_project(c, uid, body.get('threadId'), project_fields(body),
                                        [scene_fields(c, uid, s if isinstance(s, dict) else {}) for s in scenes])
            return project_detail(c, user, project_id)
        return JSONResponse({'project': run(request, action, write=True)}, status_code=201)

    @router.get('/{project_id}')
    def ver(project_id: str, request: Request):
        return {'project': run(request, lambda c, user: project_detail(c, user, project_id))}

    @router.patch('/{project_id}')
    async def cambiar(project_id: str, request: Request):
        body = await _body(request)

        def action(c, user):
            update_project(c, str(user['id']), project_id, project_fields(body, partial=True))
            return project_detail(c, user, project_id)
        return {'project': run(request, action, write=True)}

    @router.delete('/{project_id}')
    def borrar(project_id: str, request: Request):
        run(request, lambda c, user: delete_project(c, str(user['id']), project_id), write=True)
        return Response(status_code=204)

    @router.post('/{project_id}/scenes')
    async def nueva_escena(project_id: str, request: Request):
        body = await _body(request)

        def action(c, user):
            uid = str(user['id'])
            project = project_detail(c, user, project_id)  # existe y es suyo
            position = body.get('position')
            add_scene(c, uid, project['id'], scene_fields(c, uid, body),
                      position=position if type(position) is int else None)
            return project_detail(c, user, project_id)
        return JSONResponse({'project': run(request, action, write=True)}, status_code=201)

    @router.post('/{project_id}/scenes/reorder')
    async def reordenar(project_id: str, request: Request):
        body = await _body(request)

        def action(c, user):
            reorder_scenes(c, str(user['id']), project_id, body.get('sceneIds'))
            return project_detail(c, user, project_id)
        return {'project': run(request, action, write=True)}

    @router.patch('/{project_id}/scenes/{scene_id}')
    async def cambiar_escena(project_id: str, scene_id: str, request: Request):
        body = await _body(request)

        def action(c, user):
            uid = str(user['id'])
            update_scene(c, uid, project_id, scene_id, scene_fields(c, uid, body, partial=True))
            return project_detail(c, user, project_id)
        return {'project': run(request, action, write=True)}

    @router.delete('/{project_id}/scenes/{scene_id}')
    def borrar_escena(project_id: str, scene_id: str, request: Request):
        def action(c, user):
            delete_scene(c, str(user['id']), project_id, scene_id)
            return project_detail(c, user, project_id)
        return {'project': run(request, action, write=True)}

    @router.post('/{project_id}/scenes/{scene_id}/versions/{quote_id}/choose')
    def elegir_version(project_id: str, scene_id: str, quote_id: str, request: Request):
        def action(c, user):
            choose_version(c, str(user['id']), project_id, scene_id, quote_id)
            return project_detail(c, user, project_id)
        return {'project': run(request, action, write=True)}

    @router.post('/{project_id}/extend')
    async def alargar(project_id: str, request: Request):
        body = await _body(request)

        def action(c, user):
            extend_with_piece(c, user, project_id, body)
            return project_detail(c, user, project_id)
        return JSONResponse({'project': run(request, action, write=True)}, status_code=201)

    @router.patch('/{project_id}/audio')
    async def voz_y_musica(project_id: str, request: Request):
        body = await _body(request)

        def action(c, user):
            set_audio(c, user, project_id, body)
            return project_detail(c, user, project_id)
        return {'project': run(request, action, write=True)}

    @router.post('/{project_id}/montage')
    async def unir(project_id: str, request: Request):
        try:  # {"threadId"} opcional: la conversación abierta, donde Uony avisa de que está uniendo.
            body = await request.json()
        except Exception:
            body = None
        chat_thread = body.get('threadId') if isinstance(body, dict) else None

        def action(c, user):
            try:
                montage_id = prepare_project_montage(c, user, project_id, store, chat_thread)
            except ProjectError:
                raise
            except Exception:  # Redis caído: sin montaje, con un texto honesto.
                raise ProjectError(503, 'montage_unavailable',
                                   'No he podido preparar el montaje ahora. Inténtalo en un momento.') from None
            return {'montageId': montage_id, 'project': project_detail(c, user, project_id)}
        return JSONResponse(run(request, action, write=True), status_code=201)

    return router
