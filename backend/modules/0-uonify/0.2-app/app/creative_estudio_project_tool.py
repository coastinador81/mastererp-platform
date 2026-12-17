"""Herramientas de Uony para los proyectos con escenas del Estudio (dueño, 11-12-2026, boceto «Estudio v3»).

Uony guarda el storyboard como PROYECTO con sus ESCENAS (sin coste) y, al preparar la pieza de una escena (la
imagen de partida con prepare_image o su vídeo con prepare_shot_video), pasa projectNumber y scene en esa misma
llamada (BusinessTools los quita del brief y los resuelve con use_estudio_scene): finish() enlaza la cotización a esa escena como su versión elegida. Leer y guardar no gastan;
el gasto sigue siendo el clic «Crear» del cliente en cada tarjeta.

Las llamadas solo validan y leen; las escrituras van en `commit()`, dentro de la transacción de finish() bajo el
lease del turno. Los proyectos se numeran por conversación (1, 2…, del más antiguo al más nuevo), igual que las
piezas de get_estudio_progress. D-PROTECCIÓN: al modelo, solo textos, números y estados en español.
"""
from __future__ import annotations

from .creative_estudio_projects import (ASPECTS, DURATIONS, MAX_SCENES, ProjectError, add_scene, clean_text,
                                        create_project, ensure_schema, link_piece, project_detail, resolve_elements,
                                        update_scene, MAX_DIRECTION, MAX_SCENE_TITLE, MAX_TITLE)

SAVE_TOOL = 'save_estudio_project'
EDIT_TOOL = 'edit_estudio_scene'
GET_TOOL = 'get_estudio_projects'
USE_TOOL = 'use_estudio_scene'
NAMES = (SAVE_TOOL, EDIT_TOOL, GET_TOOL, USE_TOOL)

_SCENE = {'type': 'OBJECT', 'properties': {
    'title': {'type': 'STRING', 'description': 'Título corto de la escena en español (p. ej. «Atardecer»).'},
    'direction': {'type': 'STRING', 'description': (
        'Qué pasa en la escena, con calidad de cine: personajes y elementos, escenario, luz, ángulo y movimiento '
        'de cámara, acción y sonido.')},
    'durationSec': {'type': 'INTEGER', 'description': 'Duración: 4, 6 u 8 segundos (8 si no se dice).'},
    'elements': {'type': 'ARRAY', 'items': {'type': 'STRING'},
                 'description': 'Los @nombres de Estudio → Elementos que salen en la escena, tal cual.'},
}, 'required': ['title', 'direction']}

DECLARATIONS = [
    {'name': SAVE_TOOL, 'description': (
        'Guarda en Estudio un proyecto de vídeo con sus escenas en orden (el storyboard), sin coste. Úsala cuando el '
        'cliente pida un vídeo de varias escenas o planos, o apruebe un storyboard. Después, cada escena se crea con '
        'su imagen de partida (prepare_image) y su vídeo (prepare_shot_video), pasando projectNumber y scene.'),
     'parameters': {'type': 'OBJECT', 'properties': {
         'title': {'type': 'STRING', 'description': 'Nombre del proyecto (p. ej. «Vídeo para la ficha»).'},
         'productLabel': {'type': 'STRING', 'description': 'Producto protagonista, si lo hay.'},
         'aspectRatio': {'type': 'STRING', 'enum': list(ASPECTS), 'description': '16:9 horizontal o 9:16 vertical.'},
         'scenes': {'type': 'ARRAY', 'items': _SCENE, 'description': 'Las escenas en orden.'},
     }, 'required': ['title', 'aspectRatio', 'scenes']}},
    {'name': EDIT_TOOL, 'description': (
        'Cambia una escena de un proyecto del Estudio (título, indicación, duración o elementos) o añade una escena '
        'nueva con addNew. Sin coste. Las piezas ya creadas de esa escena se quedan como versiones.'),
     'parameters': {'type': 'OBJECT', 'properties': {
         'projectNumber': {'type': 'INTEGER', 'description': 'Número del proyecto según get_estudio_projects.'},
         'scene': {'type': 'INTEGER', 'description': 'Número de la escena a cambiar (o posición de la nueva).'},
         'addNew': {'type': 'BOOLEAN', 'description': 'true para añadir una escena nueva en lugar de cambiarla.'},
         'title': _SCENE['properties']['title'], 'direction': _SCENE['properties']['direction'],
         'durationSec': _SCENE['properties']['durationSec'], 'elements': _SCENE['properties']['elements'],
     }, 'required': ['projectNumber']}},
    {'name': GET_TOOL, 'description': (
        'Consulta, solo para leer, los proyectos del Estudio de esta conversación: sus escenas en orden y en qué '
        'punto está cada una (pendiente, imagen esperando «Crear», imagen lista, vídeo creándose, lista…). Úsala '
        'para saber qué escena toca después. No gasta nada.'),
     'parameters': {'type': 'OBJECT', 'properties': {}}},
]

# La pieza de una escena: projectNumber y scene van como campos opcionales de prepare_image y prepare_shot_video
# (BusinessTools los quita antes de validar el brief). Una sola llamada: ADK rechaza lotes con dos herramientas que
# preparan algo, y tras preparar una pieza el turno se cierra sin otra llamada al modelo.
SCENE_PARAMS = {
    'projectNumber': {'type': 'INTEGER', 'description': (
        'Solo si la pieza es de una escena de un proyecto del Estudio: el número del proyecto según '
        'get_estudio_projects. Va junto con scene.')},
    'scene': {'type': 'INTEGER', 'description': 'Solo con projectNumber: el número de la escena.'},
}


def with_scene_params(declaration: dict) -> dict:
    """Copia de la declaración de una pieza con los dos campos opcionales de la escena."""
    params = declaration['parameters']
    return {**declaration, 'parameters': {**params, 'properties': {**params['properties'], **SCENE_PARAMS}}}


def pop_scene(args):
    """Quita projectNumber y scene de los argumentos de una pieza. Devuelve (args sin ellos, destino o None)."""
    if not isinstance(args, dict) or not ({'projectNumber', 'scene'} & set(args)):
        return args, None
    rest = {k: v for k, v in args.items() if k not in ('projectNumber', 'scene')}
    return rest, {'projectNumber': args.get('projectNumber'), 'scene': args.get('scene')}


_UNAVAILABLE = {'error': 'not_available', 'message': 'El Estudio no está disponible en esta conversación.'}
_STATE_TEXT = {
    'pendiente': 'sin piezas todavía', 'esperando': 'pieza esperando que el cliente pulse «Crear»',
    'imagen_lista': 'imagen de partida lista: toca su vídeo', 'creandose': 'creándose',
    'lista': 'vídeo listo', 'fallida': 'no creada (sin coste): hay que volver a prepararla',
    'guardado_pendiente': 'creada, guardado pendiente',
}


class EstudioProjectTools:
    """Cerradas hasta que el worker las habilita (turno escrito y lista piloto del Estudio)."""

    def __init__(self, database, user, thread_id):
        self.database, self.user = database, user
        self.thread_id = thread_id if isinstance(thread_id, str) and thread_id else None
        self.enabled = False
        self.new_project = None      # (campos, escenas) por guardar
        self.edits = []              # (project_id, scene_id | None, campos, posición)
        self.scene_for_piece = None  # scene_id de la pieza de este turno

    def enable(self, settings, user) -> None:
        self.enabled = str(user['id']) in getattr(settings, 'creative_upload_pilot_user_ids', ())

    @property
    def prepared(self):
        return bool(self.new_project or self.edits)

    def _projects(self, c):
        return c.execute('''SELECT id FROM creative_estudio_projects WHERE user_id=%s AND thread_id=%s
            AND deleted_at IS NULL ORDER BY created_at''', (str(self.user['id']), self.thread_id)).fetchall()

    def _project(self, c, number):
        rows = self._projects(c)
        if type(number) is not int or not 1 <= number <= len(rows):
            raise ProjectError(404, 'project_not_found', 'Ese número de proyecto no existe; consulta get_estudio_projects.')
        return project_detail(c, self.user, rows[number - 1]['id'])

    def call(self, name, args) -> dict:
        if not self.enabled or not self.thread_id:
            return dict(_UNAVAILABLE)
        if not isinstance(args, dict):
            args = {}
        ensure_schema(self.database)
        try:
            with self.database.connect() as c:
                if name == GET_TOOL:
                    return self._read(c)
                if name == SAVE_TOOL:
                    return self._save(c, args)
                if name == EDIT_TOOL:
                    return self._edit(c, args)
                if name == USE_TOOL:
                    return self._use(c, args)
        except ProjectError as error:
            return {'error': error.code, 'message': error.message}
        return {'error': 'invalid_tool', 'message': 'Herramienta desconocida.'}

    def _read(self, c) -> dict:
        projects = []
        for number, row in enumerate(self._projects(c), start=1):
            detail = project_detail(c, self.user, row['id'])
            projects.append({
                'number': number, 'title': detail['title'], 'aspectRatio': detail['aspect'],
                'durationSec': detail['durationSec'], 'state': detail['state'],
                'scenes': [{'scene': s['position'], 'title': s['title'], 'durationSec': s['durationSec'],
                            'elements': ['@' + e['name'].lstrip('@') for e in s['elements']],
                            'state': _STATE_TEXT.get(s['state'], s['state'])} for s in detail['scenes']]})
        return {'projects': projects, 'count': len(projects)}

    def _scene(self, c, args, *, partial):
        uid = str(self.user['id'])
        fields = {}
        if not partial or 'title' in args:
            fields['title'] = clean_text(args.get('title'), MAX_SCENE_TITLE, 'el título de la escena')
        if not partial or 'direction' in args:
            fields['direction'] = clean_text(args.get('direction'), MAX_DIRECTION, 'la indicación', required=False) or ''
        if not partial or 'durationSec' in args:
            duration = args.get('durationSec', 8)
            duration = int(duration) if isinstance(duration, (int, float)) and int(duration) == duration else duration
            if duration not in DURATIONS:
                raise ProjectError(422, 'project_invalid', 'La duración de una escena es de 4, 6 u 8 segundos.')
            fields['duration_sec'] = duration
        if not partial or 'elements' in args:
            fields['element_ids'] = resolve_elements(c, uid, args.get('elements') or [])
        return fields

    def _save(self, c, args) -> dict:
        if self.new_project:
            return {'error': 'one_project', 'message': 'Ya has guardado un proyecto en este mensaje.'}
        scenes = args.get('scenes')
        if not isinstance(scenes, list) or not 1 <= len(scenes) <= MAX_SCENES:
            return {'error': 'project_invalid', 'message': f'Un proyecto lleva de 1 a {MAX_SCENES} escenas.'}
        if args.get('aspectRatio') not in ASPECTS:
            return {'error': 'project_invalid', 'message': 'El formato es 16:9 o 9:16.'}
        fields = {'title': clean_text(args.get('title'), MAX_TITLE, 'el nombre del proyecto'),
                  'product_label': clean_text(args.get('productLabel'), MAX_TITLE, 'el producto', required=False),
                  'aspect': args['aspectRatio']}
        parsed = [self._scene(c, s if isinstance(s, dict) else {}, partial=False) for s in scenes]
        self.new_project = (fields, parsed)
        number = len(self._projects(c)) + 1
        return {'prepared': True, 'projectNumber': number, 'scenes': len(parsed),
                'durationSec': sum(s['duration_sec'] for s in parsed), 'message': (
                    'Proyecto guardado en Estudio al terminar este mensaje, sin coste. Cuéntale al cliente las '
                    'escenas en una frase y que cada una se crea con su precio cuando pulse «Crear».')}

    def _edit(self, c, args) -> dict:
        project = self._project(c, args.get('projectNumber'))
        position = args.get('scene')
        if args.get('addNew'):
            fields = self._scene(c, args, partial=False)
            self.edits.append((project['id'], None, fields, position if type(position) is int else None))
            return {'prepared': True, 'message': 'Escena añadida al terminar este mensaje, sin coste.'}
        scene = next((s for s in project['scenes'] if s['position'] == position), None)
        if not scene:
            return {'error': 'scene_not_found', 'message': 'Ese número de escena no existe.'}
        fields = self._scene(c, args, partial=True)
        if not fields:
            return {'error': 'project_invalid', 'message': 'No has indicado qué cambiar de la escena.'}
        self.edits.append((project['id'], scene['id'], fields, None))
        return {'prepared': True, 'message': 'Escena cambiada al terminar este mensaje, sin coste.'}

    def _use(self, c, args) -> dict:
        project = self._project(c, args.get('projectNumber'))
        scene = next((s for s in project['scenes'] if s['position'] == args.get('scene')), None)
        if not scene:
            return {'error': 'scene_not_found', 'message': 'Ese número de escena no existe.'}
        self.scene_for_piece = scene['id']
        # 17-12: la pieza de una escena sale con la proporción del proyecto y los segundos de la escena,
        # aunque los ajustes de la próxima pieza del chat digan otra cosa (prueba de /video-cine en ai-dev).
        return {'ok': True, 'aspectRatio': project['aspect'], 'durationSec': scene['durationSec'],
                'message': (f'La pieza de este mensaje quedará en la escena {scene["position"]} '
                            f'«{scene["title"]}».')}

    def commit(self, c, user, *, piece_kind=None, quote_id=None) -> None:
        """En finish(), bajo el lease. Guarda el proyecto o las ediciones y enlaza la pieza del turno."""
        try:
            self._commit(c, str(user['id']), piece_kind, quote_id)
        except ProjectError as error:
            from fastapi import HTTPException
            raise HTTPException(409, detail={'error': error.code, 'message': error.message}) from None

    def _commit(self, c, uid, piece_kind, quote_id) -> None:
        if self.new_project:
            fields, scenes = self.new_project
            create_project(c, uid, self.thread_id, fields, scenes)
        for project_id, scene_id, fields, position in self.edits:
            if scene_id is None:
                add_scene(c, uid, project_id, fields, position=position)
            else:
                update_scene(c, uid, project_id, scene_id, fields)
        if self.scene_for_piece and piece_kind and quote_id:
            link_piece(c, uid, self.scene_for_piece, quote_id, piece_kind)
