"""Ajustes de la próxima pieza (boceto v3 de Estudio, 11-12-2026).

En el chat de Estudio el cliente elige, antes de pedirla, cómo quiere la próxima pieza: imagen, vídeo, voz o música,
horizontal (16:9) o vertical (9:16) y el modelo, como en Flow (12-12, decisión del dueño: fuera alta/media/baja; la
lista sale de creative_estudio_models y empieza por «Auto (Uony)»). Se guardan por cuenta y mandan sobre lo
que proponga el modelo: al preparar una imagen o un vídeo desde texto, el servidor pone esa proporción y esa calidad
en la llamada (`apply_next_piece`), así lo elegido en pantalla es lo que se cotiza y se crea.

  GET /api/uony/estudio/next-piece → {kind, aspect, model, modelName, duration, count, durations, estimateEur}
  PUT /api/uony/estudio/next-piece  {kind, aspect, model, duration, count} → lo guardado

Sin coste: guardar ajustes no cotiza ni crea nada. Tabla creada en tiempo de ejecución (el repositorio de
migraciones no es accesible desde aquí), como creative_estudio_hidden_pieces.
"""
from __future__ import annotations

import json
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from .onboarding import require_user
from .security import require_origin

_DDL = '''CREATE TABLE IF NOT EXISTS creative_estudio_next_piece(
    user_id uuid PRIMARY KEY, settings jsonb NOT NULL, updated_at timestamptz NOT NULL DEFAULT now())'''
_ready = {'table': False}


class NextPiece(BaseModel):
    model_config = ConfigDict(extra='forbid')
    kind: Literal['image', 'video', 'voice', 'music'] = 'video'
    aspect: Literal['16:9', '9:16'] = '16:9'
    # 12-12 (como Flow): el id del modelo elegido o «auto» (Uony elige). Se valida contra creative_estudio_models.
    model: str = Field(default='auto', max_length=80, pattern=r'^[a-z0-9.\-]+$')
    # Antes de 12-12 se elegía calidad; se conserva solo para leer lo guardado (ya no manda: Auto = media).
    quality: Literal['alta', 'media', 'baja'] = 'media'
    # 12-12 (dueño): segundos de cada plano, hasta el máximo del modelo de esa calidad. El vídeo completo no tiene
    # límite: se une con más planos en el montaje.
    duration: Literal[4, 6, 8] = 8
    # 12-12 (boceto v3): versiones de la misma pieza, x1 a x4. Cada una es una cotización y una pieza propias.
    count: Literal[1, 2, 3, 4] = 1


DEFAULT = NextPiece()


def video_durations(quality: str, model: str | None = None) -> list[int]:
    """Las duraciones de plano que admite el modelo de vídeo elegido o el de esa calidad (Veo 3.1 y Fast: 4, 6 u 8)."""
    from .creative_google_capabilities import ModelId
    from .creative_video_contracts import VERIFIED_VIDEO_DURATIONS
    by_model = {ModelId.VEO_31.value: (4, 6, 8), ModelId.VEO_31_FAST.value: (4, 6, 8)}
    try:
        from .creative_clips_only_text_direction import text_video_model
        model = text_video_model(quality, model)
    except Exception:  # Sin catálogo legible: las verificadas para los dos Veo.
        model = None
    return sorted(set(by_model.get(model, VERIFIED_VIDEO_DURATIONS)) & set(VERIFIED_VIDEO_DURATIONS))


def chosen_model(value: NextPiece) -> str | None:
    """El id elegido si Estudio lo sabe crear para ese tipo; None = «Auto (Uony)»."""
    from .creative_estudio_models import AUTO, valid_model
    return None if value.model == AUTO or not valid_model(value.kind, value.model) else value.model


def _view(value: NextPiece) -> dict:
    from .model_naming import display_name
    model = chosen_model(value)
    durations = video_durations('media', model)
    data = value.model_dump(exclude={'quality'})
    data['model'] = model or 'auto'
    if data['duration'] not in durations:
        data['duration'] = max(durations)
    from .creative_estudio_estimate import next_piece_estimate_eur
    estimate = next_piece_estimate_eur(data['kind'], 'media', data['duration'], model=model)
    return {**data, 'modelName': display_name(model) if model else 'Auto (Uony)', 'durations': durations,
            'estimateEur': estimate}


def _table(c) -> None:
    if not _ready['table']:
        c.execute(_DDL)
        _ready['table'] = True


def load_next_piece(c, user_id) -> NextPiece | None:
    """Lo que el cliente eligió, o None si nunca eligió (entonces manda lo que pida en el chat)."""
    _table(c)
    row = c.execute('SELECT settings FROM creative_estudio_next_piece WHERE user_id=%s', (str(user_id),)).fetchone()
    if not row:
        return None
    raw = row['settings']
    try:
        return NextPiece.model_validate(json.loads(raw) if isinstance(raw, str) else raw)
    except ValueError:
        return None


def apply_next_piece(tool_name: str, args: dict, settings: NextPiece | None, *, image_tool: str,
                     video_tool: str, shot_tool: str | None = None) -> dict:
    """Pone lo elegido en la llamada: proporción y calidad en la imagen; además los segundos en el vídeo desde
    texto; proporción y segundos en el vídeo de un plano. El resto de herramientas quedan como estaban."""
    if settings is None or not isinstance(args, dict):
        return args
    model = chosen_model(settings)
    if tool_name in (image_tool, video_tool, shot_tool):   # el modelo lo pone solo el servidor, nunca Uony
        args = {key: value for key, value in args.items() if key != 'model'}
    if tool_name == image_tool:
        chosen = {'model': model} if settings.kind == 'image' and model else {}
        return {**args, 'aspectRatio': settings.aspect, 'quality': 'media', **chosen}
    if tool_name == video_tool:
        chosen = {'model': model} if settings.kind == 'video' and model else {}
        return {**args, 'aspectRatio': settings.aspect, 'quality': 'media', 'durationSeconds': settings.duration,
                **chosen}
    if shot_tool and tool_name == shot_tool:
        chosen = {'model': model} if settings.kind == 'video' and model else {}
        return {**args, 'aspectRatio': settings.aspect, 'durationSeconds': settings.duration, **chosen}
    return args


KIND_MISMATCH = {'error': 'next_piece_kind',
                 'message': ('El cliente eligió «Imagen» en los ajustes de la próxima pieza. Prepara una imagen, '
                             'o dile que cambie el ajuste a «Vídeo» si quiere un vídeo.')}


def kind_mismatch(tool_name: str, settings: NextPiece | None, *, video_tool: str) -> dict | None:
    """Con «Imagen» elegido, Uony no prepara un vídeo desde texto: se lo devuelve para que prepare la imagen.
    Con «Vídeo» puede preparar antes la imagen de partida, así que no se bloquea nada."""
    if settings is not None and settings.kind == 'image' and tool_name == video_tool:
        return dict(KIND_MISMATCH)
    return None


def routes(settings, database):
    router = APIRouter(prefix='/api/uony/estudio')

    @router.get('/next-piece')
    def get_next_piece(request: Request):
        with database.connect() as c:
            user = require_user(c, request)
            saved = load_next_piece(c, user['id'])
        return _view(saved or DEFAULT)

    @router.put('/next-piece')
    def put_next_piece(body: NextPiece, request: Request):
        require_origin(request, settings.origin)
        from .creative_estudio_models import valid_model
        if not valid_model(body.kind, body.model):
            raise HTTPException(400, detail={'error': 'model_unavailable',
                                             'message': 'Ese modelo no está disponible para este tipo de pieza.'})
        with database.connect() as c:
            user = require_user(c, request)
            _table(c)
            c.execute('''INSERT INTO creative_estudio_next_piece(user_id, settings) VALUES (%s, %s::jsonb)
                         ON CONFLICT (user_id) DO UPDATE SET settings=excluded.settings, updated_at=now()''',
                      (str(user['id']), json.dumps(body.model_dump())))
        return _view(body)

    return router
