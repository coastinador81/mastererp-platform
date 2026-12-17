"""Configuración → Skills (dueño, 17-12-2026): las skills de Uony de la cuenta, como en Claude.

  GET    /api/uony/skills                 → {"skills":[{name,title,description,origin:'uonify'|'own',enabled}]}
  POST   /api/uony/skills                 → 201 {"skill"} (multipart: file = SKILL.md o .zip con la carpeta)
  PATCH  /api/uony/skills/{name}          → {"skill"} ({"enabled": true|false})
  DELETE /api/uony/skills/{name}          → 204 (solo las propias; las de Uonify se desactivan)
  GET    /api/uony/skills/{name}/download → el SKILL.md (para verla o editarla y volver a subirla)
Subir una skill con el mismo name que una propia la sustituye. Errores {"error","message"} en español llano.
"""
from __future__ import annotations

import json

from fastapi import APIRouter, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse, Response

from .creative_generation_ledger import _active_user
from .onboarding import require_user
from .security import require_origin
from .uony_skills import (MAX_FILE, SkillError, available, body_of, delete_own, ensure_schema, parse_upload,
                          save_own, set_enabled)

RUTA = '/api/uony/skills'


def routes(settings, database):
    router = APIRouter(prefix=RUTA)

    def run(request: Request, action, *, write=False):
        if write:
            require_origin(request, settings.origin)
        ensure_schema(database)
        try:
            with database.connect() as c:
                user = _active_user(c, require_user(c, request))
                return action(c, user)
        except SkillError as error:
            raise HTTPException(error.status, detail={'error': error.code, 'message': error.message}) from None

    @router.get('')
    def listar(request: Request):
        return run(request, lambda c, user: {'skills': available(c, user['id'])})

    @router.post('')
    async def subir(request: Request, file: UploadFile):
        data = await file.read(MAX_FILE + 1)
        skill_name = file.filename or 'SKILL.md'

        def action(c, user):
            return save_own(c, user['id'], parse_upload(skill_name, data))
        return JSONResponse({'skill': run(request, action, write=True)}, status_code=201)

    @router.patch('/{name}')
    async def cambiar(name: str, request: Request):
        try:
            body = await request.json()
        except Exception:
            body = None
        if not isinstance(body, dict) or not isinstance(body.get('enabled'), bool):
            raise HTTPException(422, detail={'error': 'skill_invalid', 'message': 'La petición no es válida.'})
        return {'skill': run(request, lambda c, user: set_enabled(c, user['id'], name, body['enabled']), write=True)}

    @router.delete('/{name}')
    def borrar(name: str, request: Request):
        run(request, lambda c, user: delete_own(c, user['id'], name), write=True)
        return Response(status_code=204)

    @router.get('/{name}/download')
    def descargar(name: str, request: Request):
        def action(c, user):
            item = next((i for i in available(c, user['id']) if i['name'] == name), None)
            if item is None:
                raise SkillError(404, 'skill_not_found', 'Esa skill no existe.')
            return (f'---\nname: {name}\ntitle: {json.dumps(item["title"], ensure_ascii=False)}\n'
                    f'description: {json.dumps(item["description"], ensure_ascii=False)}\n---\n\n'
                    + body_of(c, user['id'], name) + '\n')
        text = run(request, action)
        return Response(text, media_type='text/markdown; charset=utf-8',
                        headers={'Content-Disposition': f'attachment; filename="{name}-SKILL.md"'})

    return router
