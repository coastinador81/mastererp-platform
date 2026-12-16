"""Estudio · proyectos con escenas (dueño, 11-12-2026, boceto «Estudio v3»).

Hasta ahora cada pieza del Estudio iba suelta: una tarjeta «Para crear» con su cotización en
creative_execution_quotes. Un PROYECTO agrupa ESCENAS ordenadas; cada escena guarda su indicación (lo que pasa,
luz, ángulo y cámara), su duración y los Elementos (@) que salen en ella, y sus PIEZAS: las cotizaciones del motor
090 que se prepararon para esa escena (imagen de partida, vídeo…). Cada pieza nueva de una escena es una VERSIÓN;
`chosen` marca la que usa el proyecto. Nada de aquí cotiza, autoriza ni gasta: el estado de cada pieza se sigue
leyendo por su cotización (quote_job_status), igual que la tarjeta del chat.

Tablas: las crea `ensure_schema` si no existen (mismo SQL que la migración 157 preparada para database), porque el
puente de migraciones no es alcanzable desde la nube. Todo cae en cascada con users (baja de cuenta) y con su
proyecto. CARD-SAFE: al navegador y al modelo solo van ids propios del cliente, textos y estados; nunca rutas,
hashes ni importes.
"""
from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID, uuid4

from .creative_clips_only_clip_status import quote_job_status
from .creative_clips_only_plan_bootstrap import ESTUDIO_CLIP_THREAD_PREFIX

ASPECTS = ('16:9', '9:16')
RESOLUTIONS = ('720p', '1080p')
DURATIONS = (4, 6, 8)
MAX_TRIM_SECONDS = 600
MIN_TRIM_SECONDS = 0.5
KINDS = ('imagen', 'video', 'voz', 'musica')
MAX_SCENES = 60
MAX_ELEMENTS = 8
MAX_TITLE = 120
MAX_SCENE_TITLE = 80
MAX_DIRECTION = 2000

SCHEMA = """
CREATE TABLE IF NOT EXISTS creative_estudio_projects (
    user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    id uuid NOT NULL,
    thread_id text NOT NULL CHECK (thread_id ~ '^[A-Za-z0-9_-]{1,80}$'),
    title text NOT NULL CHECK (char_length(btrim(title)) BETWEEN 1 AND 120),
    product_label text CHECK (product_label IS NULL OR char_length(btrim(product_label)) BETWEEN 1 AND 120),
    aspect text NOT NULL DEFAULT '16:9' CHECK (aspect IN ('16:9','9:16')),
    resolution text NOT NULL DEFAULT '720p' CHECK (resolution IN ('720p','1080p')),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    deleted_at timestamptz,
    PRIMARY KEY (user_id,id)
);
CREATE INDEX IF NOT EXISTS creative_estudio_projects_recent
    ON creative_estudio_projects(user_id,updated_at DESC) WHERE deleted_at IS NULL;
CREATE TABLE IF NOT EXISTS creative_estudio_scenes (
    user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    project_id uuid NOT NULL,
    id uuid NOT NULL,
    position smallint NOT NULL CHECK (position BETWEEN 1 AND 60),
    title text NOT NULL CHECK (char_length(btrim(title)) BETWEEN 1 AND 80),
    direction text NOT NULL DEFAULT '' CHECK (char_length(direction) <= 2000),
    duration_sec smallint NOT NULL DEFAULT 8 CHECK (duration_sec IN (4,6,8)),
    element_ids uuid[] NOT NULL DEFAULT '{}' CHECK (cardinality(element_ids) <= 8),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    deleted_at timestamptz,
    PRIMARY KEY (user_id,id),
    FOREIGN KEY (user_id,project_id) REFERENCES creative_estudio_projects(user_id,id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS creative_estudio_scenes_order
    ON creative_estudio_scenes(user_id,project_id,position) WHERE deleted_at IS NULL;
CREATE TABLE IF NOT EXISTS creative_estudio_scene_pieces (
    user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    quote_id uuid NOT NULL,
    scene_id uuid NOT NULL,
    kind text NOT NULL CHECK (kind IN ('imagen','video','voz','musica')),
    chosen boolean NOT NULL DEFAULT false,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id,quote_id),
    FOREIGN KEY (user_id,scene_id) REFERENCES creative_estudio_scenes(user_id,id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS creative_estudio_scene_pieces_scene
    ON creative_estudio_scene_pieces(user_id,scene_id,created_at);
CREATE UNIQUE INDEX IF NOT EXISTS creative_estudio_scene_pieces_chosen
    ON creative_estudio_scene_pieces(user_id,scene_id,kind) WHERE chosen;
-- Paso 7 del boceto v3 (15-12-2026): Recortar una escena, y la voz, la música y el último «Unir» del proyecto.
ALTER TABLE creative_estudio_scenes ADD COLUMN IF NOT EXISTS trim_in_ms integer
    CHECK (trim_in_ms IS NULL OR trim_in_ms BETWEEN 0 AND 600000);
ALTER TABLE creative_estudio_scenes ADD COLUMN IF NOT EXISTS trim_out_ms integer
    CHECK (trim_out_ms IS NULL OR trim_out_ms BETWEEN 500 AND 600000);
ALTER TABLE creative_estudio_projects ADD COLUMN IF NOT EXISTS voice_quote_id uuid;
ALTER TABLE creative_estudio_projects ADD COLUMN IF NOT EXISTS music_quote_id uuid;
ALTER TABLE creative_estudio_projects ADD COLUMN IF NOT EXISTS montage_id uuid;
"""

_ready: set[str] = set()  # Una vez por base y esquema (las pruebas usan un esquema por prueba).


class ProjectError(Exception):
    """Petición no válida o recurso ajeno. `code` y `message` en español llano para el cliente."""

    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def ensure_schema(database) -> None:
    """Crea las tablas una vez por proceso, en su propia transacción (idempotente; el bloqueo evita dos CREATE a la
    vez). Se marca hecho solo tras el commit."""
    key = repr(sorted((getattr(database, 'config', None) or {}).items()))
    if key in _ready:
        return
    with database.connect() as c:
        c.execute('SELECT pg_advisory_xact_lock(71072157)')
        c.execute(SCHEMA)
    _ready.add(key)


# ---------- validación ----------

def clean_text(value, limit: int, label: str, *, required=True) -> str | None:
    text = value.strip() if isinstance(value, str) else ''
    if not text:
        if required:
            raise ProjectError(422, 'project_invalid', f'Falta {label}.')
        return None
    if len(text) > limit or not text.replace('\n', ' ').isprintable():
        raise ProjectError(422, 'project_invalid', f'{label.capitalize()} no es válido (máximo {limit} caracteres).')
    return text


def _uuid(value, code='project_not_found', message='Ese proyecto no existe.') -> UUID:
    try:
        return UUID(str(value))
    except (ValueError, TypeError, AttributeError):
        raise ProjectError(404, code, message) from None


def resolve_elements(c, user_id, values) -> list[UUID]:
    """Ids o @nombres de Elementos del propio cliente → ids. Fail-closed si alguno no es suyo."""
    if values in (None, ''):
        return []
    if not isinstance(values, (list, tuple)) or len(values) > MAX_ELEMENTS:
        raise ProjectError(422, 'project_invalid', f'Una escena admite hasta {MAX_ELEMENTS} elementos.')
    out: list[UUID] = []
    for raw in values:
        if not isinstance(raw, str) or not raw.strip():
            raise ProjectError(422, 'project_invalid', 'Un elemento de la escena no es válido.')
        text = raw.strip().lstrip('@').strip()
        try:
            row = c.execute('SELECT id FROM creative_elements WHERE user_id=%s AND id=%s',
                            (user_id, UUID(text))).fetchone()
        except ValueError:
            rows = c.execute(
                '''SELECT id FROM creative_elements WHERE user_id=%s
                   AND (lower(ltrim(btrim(name),'@'))=lower(%s)
                        OR lower(replace(ltrim(btrim(name),'@'),' ',''))=lower(replace(%s,' ','')))''',
                (user_id, text, text)).fetchall()
            if len(rows) > 1:
                raise ProjectError(409, 'element_ambiguous', f'Hay varios elementos llamados «{text}».')
            row = rows[0] if rows else None
        if not row:
            raise ProjectError(409, 'element_not_found', f'No encuentro el elemento «{text}» en Estudio → Elementos.')
        if row['id'] not in out:
            out.append(row['id'])
    return out


def scene_fields(c, user_id, body: dict, *, partial=False) -> dict:
    fields = {}
    if not partial or 'title' in body:
        fields['title'] = clean_text(body.get('title'), MAX_SCENE_TITLE, 'el título de la escena')
    if not partial or 'direction' in body:
        fields['direction'] = clean_text(body.get('direction'), MAX_DIRECTION, 'la indicación', required=False) or ''
    if not partial or 'durationSec' in body:
        duration = body.get('durationSec', 8)
        if type(duration) is not int or duration not in DURATIONS:
            raise ProjectError(422, 'project_invalid', 'La duración de una escena es de 4, 6 u 8 segundos.')
        fields['duration_sec'] = duration
    if not partial or 'elements' in body:
        fields['element_ids'] = resolve_elements(c, user_id, body.get('elements'))
    if 'trim' in body:
        fields['trim_in_ms'], fields['trim_out_ms'] = trim_fields(body.get('trim'))
    return fields


def trim_fields(value) -> tuple[int | None, int | None]:
    """Recortar (paso 7): {"inSec","outSec"} en segundos de la pieza, o null para quitar el recorte."""
    if value is None:
        return None, None
    start, end = (value.get('inSec'), value.get('outSec')) if isinstance(value, dict) else (None, None)
    numbers = all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in (start, end))
    if (not numbers or not 0 <= start < end <= MAX_TRIM_SECONDS or end - start < MIN_TRIM_SECONDS):
        raise ProjectError(422, 'project_invalid', 'El recorte no es válido: el final debe ir al menos medio '
                                                   'segundo después del inicio.')
    return round(start * 1000), round(end * 1000)


def project_fields(body: dict, *, partial=False) -> dict:
    fields = {}
    if not partial or 'title' in body:
        fields['title'] = clean_text(body.get('title'), MAX_TITLE, 'el nombre del proyecto')
    if 'productLabel' in body:
        fields['product_label'] = clean_text(body.get('productLabel'), MAX_TITLE, 'el producto', required=False)
    if not partial or 'aspect' in body:
        aspect = body.get('aspect', '16:9')
        if aspect not in ASPECTS:
            raise ProjectError(422, 'project_invalid', 'El formato es 16:9 (horizontal) o 9:16 (vertical).')
        fields['aspect'] = aspect
    if not partial or 'resolution' in body:
        resolution = body.get('resolution', '720p')
        if resolution not in RESOLUTIONS:
            raise ProjectError(422, 'project_invalid', 'La resolución es 720p o 1080p.')
        fields['resolution'] = resolution
    return fields


# ---------- escritura ----------

def _project_row(c, user_id, project_id):
    row = c.execute('''SELECT * FROM creative_estudio_projects
        WHERE user_id=%s AND id=%s AND deleted_at IS NULL''', (user_id, _uuid(project_id))).fetchone()
    if not row:
        raise ProjectError(404, 'project_not_found', 'Ese proyecto no existe.')
    return row


def _scene_row(c, user_id, project_id, scene_id):
    row = c.execute('''SELECT * FROM creative_estudio_scenes WHERE user_id=%s AND project_id=%s AND id=%s
        AND deleted_at IS NULL''', (user_id, project_id, _uuid(scene_id, 'scene_not_found',
                                                               'Esa escena no existe.'))).fetchone()
    if not row:
        raise ProjectError(404, 'scene_not_found', 'Esa escena no existe.')
    return row


def _touch(c, user_id, project_id):
    c.execute('UPDATE creative_estudio_projects SET updated_at=now() WHERE user_id=%s AND id=%s',
              (user_id, project_id))


def _live_scenes(c, user_id, project_id):
    return c.execute('''SELECT * FROM creative_estudio_scenes WHERE user_id=%s AND project_id=%s
        AND deleted_at IS NULL ORDER BY position, created_at''', (user_id, project_id)).fetchall()


def _renumber(c, user_id, project_id, ordered_ids):
    for position, scene_id in enumerate(ordered_ids, start=1):
        c.execute('''UPDATE creative_estudio_scenes SET position=%s, updated_at=now()
            WHERE user_id=%s AND project_id=%s AND id=%s''', (position, user_id, project_id, scene_id))


def create_project(c, user_id, thread_id: str, fields: dict, scenes: list[dict] | None = None) -> UUID:
    if not isinstance(thread_id, str) or not thread_id or thread_id.startswith(ESTUDIO_CLIP_THREAD_PREFIX):
        raise ProjectError(422, 'project_invalid', 'Falta la conversación del proyecto.')
    project_id = uuid4()
    c.execute('''INSERT INTO creative_estudio_projects (user_id,id,thread_id,title,product_label,aspect,resolution)
        VALUES (%s,%s,%s,%s,%s,%s,%s)''',
              (user_id, project_id, thread_id, fields['title'], fields.get('product_label'),
               fields.get('aspect', '16:9'), fields.get('resolution', '720p')))
    for scene in scenes or []:
        add_scene(c, user_id, project_id, scene)
    return project_id


def update_project(c, user_id, project_id, fields: dict) -> None:
    row = _project_row(c, user_id, project_id)
    if not fields:
        return
    sets = ', '.join(f'{column}=%s' for column in fields)
    c.execute(f'UPDATE creative_estudio_projects SET {sets}, updated_at=now() WHERE user_id=%s AND id=%s',
              (*fields.values(), user_id, row['id']))


def delete_project(c, user_id, project_id) -> None:
    row = _project_row(c, user_id, project_id)
    c.execute('UPDATE creative_estudio_projects SET deleted_at=now() WHERE user_id=%s AND id=%s',
              (user_id, row['id']))


def add_scene(c, user_id, project_id, fields: dict, *, position: int | None = None) -> UUID:
    live = _live_scenes(c, user_id, project_id)
    if len(live) >= MAX_SCENES:
        raise ProjectError(409, 'project_full', f'Un proyecto admite hasta {MAX_SCENES} escenas.')
    scene_id = uuid4()
    c.execute('''INSERT INTO creative_estudio_scenes
        (user_id,project_id,id,position,title,direction,duration_sec,element_ids)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s)''',
              (user_id, project_id, scene_id, len(live) + 1, fields['title'], fields.get('direction', ''),
               fields.get('duration_sec', 8), fields.get('element_ids', [])))
    if position is not None and 1 <= position <= len(live):
        ordered = [row['id'] for row in live]
        ordered.insert(position - 1, scene_id)
        _renumber(c, user_id, project_id, ordered)
    _touch(c, user_id, project_id)
    return scene_id


def update_scene(c, user_id, project_id, scene_id, fields: dict) -> None:
    project = _project_row(c, user_id, project_id)
    scene = _scene_row(c, user_id, project['id'], scene_id)
    if not fields:
        return
    sets = ', '.join(f'{column}=%s' for column in fields)
    c.execute(f'UPDATE creative_estudio_scenes SET {sets}, updated_at=now() WHERE user_id=%s AND id=%s',
              (*fields.values(), user_id, scene['id']))
    _touch(c, user_id, project['id'])


def delete_scene(c, user_id, project_id, scene_id) -> None:
    project = _project_row(c, user_id, project_id)
    scene = _scene_row(c, user_id, project['id'], scene_id)
    c.execute('UPDATE creative_estudio_scenes SET deleted_at=now() WHERE user_id=%s AND id=%s',
              (user_id, scene['id']))
    _renumber(c, user_id, project['id'], [r['id'] for r in _live_scenes(c, user_id, project['id'])])
    _touch(c, user_id, project['id'])


def reorder_scenes(c, user_id, project_id, scene_ids) -> None:
    project = _project_row(c, user_id, project_id)
    live = [row['id'] for row in _live_scenes(c, user_id, project['id'])]
    if not isinstance(scene_ids, list):
        raise ProjectError(422, 'project_invalid', 'Envía el orden de todas las escenas.')
    wanted = [_uuid(value, 'scene_not_found', 'Esa escena no existe.') for value in scene_ids]
    if sorted(map(str, wanted)) != sorted(map(str, live)):
        raise ProjectError(409, 'scenes_changed', 'Las escenas han cambiado; vuelve a cargar el proyecto.')
    _renumber(c, user_id, project['id'], wanted)
    _touch(c, user_id, project['id'])


def link_piece(c, user_id, scene_id, quote_id, kind: str) -> None:
    """Una pieza recién cotizada pasa a ser la versión elegida de su escena (la anterior queda como versión)."""
    if kind not in KINDS:
        raise ProjectError(422, 'project_invalid', 'Tipo de pieza no válido.')
    c.execute('''UPDATE creative_estudio_scene_pieces SET chosen=false
        WHERE user_id=%s AND scene_id=%s AND kind=%s AND chosen''', (user_id, scene_id, kind))
    c.execute('''INSERT INTO creative_estudio_scene_pieces (user_id,quote_id,scene_id,kind,chosen)
        VALUES (%s,%s,%s,%s,true) ON CONFLICT (user_id,quote_id) DO NOTHING''',
              (user_id, _uuid(quote_id), scene_id, kind))
    row = c.execute('SELECT project_id FROM creative_estudio_scenes WHERE user_id=%s AND id=%s',
                    (user_id, scene_id)).fetchone()
    if row:
        _touch(c, user_id, row['project_id'])


def choose_version(c, user_id, project_id, scene_id, quote_id) -> None:
    project = _project_row(c, user_id, project_id)
    scene = _scene_row(c, user_id, project['id'], scene_id)
    piece = c.execute('''SELECT kind FROM creative_estudio_scene_pieces WHERE user_id=%s AND scene_id=%s
        AND quote_id=%s''', (user_id, scene['id'], _uuid(quote_id, 'version_not_found',
                                                          'Esa versión no existe.'))).fetchone()
    if not piece:
        raise ProjectError(404, 'version_not_found', 'Esa versión no existe.')
    c.execute('''UPDATE creative_estudio_scene_pieces SET chosen=false
        WHERE user_id=%s AND scene_id=%s AND kind=%s AND chosen''', (user_id, scene['id'], piece['kind']))
    c.execute('''UPDATE creative_estudio_scene_pieces SET chosen=true WHERE user_id=%s AND quote_id=%s''',
              (user_id, _uuid(quote_id)))
    _touch(c, user_id, project['id'])


# ---------- lectura ----------

_CREATING = {'creating', 'queued', 'running', 'generating', 'adopting', 'delivering', 'unconfirmed',
             'generated_delivery_pending'}
_FAILED = {'failed', 'google_no_video', 'expired'}


def piece_state(status: str) -> str:
    if status == 'ready':
        return 'lista'
    if status == 'quoted':
        return 'esperando'
    if status in _FAILED:
        return 'fallida'
    if status == 'generated_delivery_failed':
        return 'guardado_pendiente'
    return 'creandose'


def _hidden(c, user_id) -> set[str]:
    """Piezas que el cliente borró en la Biblioteca (tabla del hilo de pantalla, si existe)."""
    if not c.execute("SELECT to_regclass('creative_estudio_hidden_pieces') AS t").fetchone()['t']:
        return set()
    return {str(r['quote_id']) for r in c.execute(
        'SELECT quote_id FROM creative_estudio_hidden_pieces WHERE user_id=%s', (user_id,)).fetchall()}


def _pieces(c, user, scene_ids, now, hidden):
    if not scene_ids:
        return {}
    rows = c.execute('''SELECT p.scene_id, p.quote_id, p.kind, p.chosen, p.created_at,
            q.id, q.expires_at, q.quote_snapshot, q.thread_id
        FROM creative_estudio_scene_pieces p
        JOIN creative_execution_quotes q ON q.user_id=p.user_id AND q.id=p.quote_id
        WHERE p.user_id=%s AND p.scene_id = ANY(%s) ORDER BY p.created_at''',
                     (str(user['id']), list(scene_ids))).fetchall()
    out: dict = {}
    for row in rows:
        if str(row['quote_id']) in hidden:
            continue
        status = quote_job_status(c, user, row, now)
        thread = row['thread_id'] or ''
        out.setdefault(row['scene_id'], []).append({
            'quoteId': str(row['quote_id']), 'kind': row['kind'], 'chosen': bool(row['chosen']),
            'createdAt': row['created_at'].isoformat(), 'status': status['status'],
            'state': piece_state(status['status']), 'jobId': status.get('jobId'),
            'threadId': thread[len(ESTUDIO_CLIP_THREAD_PREFIX):] if thread.startswith(ESTUDIO_CLIP_THREAD_PREFIX)
            else thread})
    return out


def _current(versions, kind):
    of_kind = [v for v in versions if v['kind'] == kind]
    chosen = [v for v in of_kind if v['chosen']]
    return (chosen or of_kind[-1:] or [None])[0]


def _scene_view(scene, versions, elements):
    video, image = _current(versions, 'video'), _current(versions, 'imagen')
    current = video or image
    if video:
        state, stage = video['state'], 'video'
    elif image:
        state, stage = ('creandose' if image['state'] == 'lista' else image['state']), 'imagen'
        if image['state'] == 'lista':
            state = 'imagen_lista'
    else:
        state, stage = 'pendiente', None
    return {'id': str(scene['id']), 'position': scene['position'], 'title': scene['title'],
            'direction': scene['direction'], 'durationSec': scene['duration_sec'],
            'elements': [elements[e] for e in scene['element_ids'] if e in elements],
            'trim': _trim_view(scene),
            'state': state, 'stage': stage, 'current': current, 'versions': versions}


def _trim_view(scene):
    start, end = scene.get('trim_in_ms'), scene.get('trim_out_ms')
    if start is None or end is None:
        return None
    return {'inSec': start / 1000, 'outSec': end / 1000}


def _project_state(scenes):
    if not scenes:
        return 'borrador', 0
    done = sum(1 for s in scenes if s['stage'] == 'video' and s['state'] == 'lista')
    if done == len(scenes):
        return 'lista', done
    if any(s['state'] in ('creandose', 'guardado_pendiente') for s in scenes):
        return 'creandose', done
    return 'borrador', done


def _elements(c, user_id, ids):
    if not ids:
        return {}
    rows = c.execute('SELECT id,type,name FROM creative_elements WHERE user_id=%s AND id = ANY(%s)',
                     (user_id, list(ids))).fetchall()
    return {r['id']: {'id': str(r['id']), 'type': r['type'], 'name': r['name']} for r in rows}


def project_detail(c, user, project_id, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    user_id = str(user['id'])
    project = _project_row(c, user_id, project_id)
    scenes = _live_scenes(c, user_id, project['id'])
    pieces = _pieces(c, user, [s['id'] for s in scenes], now, _hidden(c, user_id))
    elements = _elements(c, user_id, {e for s in scenes for e in s['element_ids']})
    views = [_scene_view(s, pieces.get(s['id'], []), elements) for s in scenes]
    state, done = _project_state(views)
    used = []
    for view in views:
        used += [element for element in view['elements'] if element not in used]
    return {**_header(project, views, state, done), 'scenes': views, 'elements': used}


def _header(project, views, state, done):
    creating = next((v['position'] for v in views if v['state'] in ('creandose', 'imagen_lista')), None)
    seconds = sum(v['trim']['outSec'] - v['trim']['inSec'] if v['trim'] else v['durationSec'] for v in views)
    return {'id': str(project['id']), 'title': project['title'], 'productLabel': project['product_label'],
            'threadId': project['thread_id'], 'aspect': project['aspect'], 'resolution': project['resolution'],
            'sceneCount': len(views), 'durationSec': round(seconds, 1), 'state': state,
            'progress': {'done': done, 'total': len(views), 'creatingScene': creating},
            'voiceQuoteId': _str(project.get('voice_quote_id')), 'musicQuoteId': _str(project.get('music_quote_id')),
            'montageId': _str(project.get('montage_id')),
            'createdAt': project['created_at'].isoformat(), 'updatedAt': project['updated_at'].isoformat()}


def _str(value):
    return str(value) if value is not None else None


def list_projects(c, user, *, thread_id: str | None = None, limit: int = 40) -> list[dict]:
    user_id = str(user['id'])
    rows = c.execute('''SELECT id FROM creative_estudio_projects WHERE user_id=%s AND deleted_at IS NULL
        AND (%s::text IS NULL OR thread_id=%s) ORDER BY updated_at DESC LIMIT %s''',
                     (user_id, thread_id, thread_id, limit)).fetchall()
    now = datetime.now(timezone.utc)
    out = []
    for row in rows:
        detail = project_detail(c, user, row['id'], now)
        out.append({key: value for key, value in detail.items() if key not in ('scenes', 'elements')})
    return out
