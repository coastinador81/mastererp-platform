"""Skills de Uony, como las de Claude (decisión del dueño, 17-12-2026).

Una skill es un SKILL.md: cabecera con name (el «/nombre»), description (cuándo usarla) y, opcional, title (el
nombre que ve el cliente); debajo, las instrucciones. Dos orígenes:
  · Catálogo de Uonify: app/skills_catalog/<name>/SKILL.md, para todas las cuentas (se pueden desactivar).
  · Propias del cliente: las sube en Configuración → Skills (tabla runtime uony_skills).
Uony ve el nombre y la descripción de cada skill activa; la carga con use_skill cuando encaja, o el cliente la
pide con «/nombre» al empezar su mensaje. Una skill usada sigue activa en esa conversación unas horas, para que
los pasos siguientes («sigue») la conserven. Una skill solo aporta instrucciones: nunca herramientas ni permisos.
"""
from __future__ import annotations

import io
import re
import zipfile
from functools import lru_cache
from pathlib import Path

import yaml

CATALOG_DIR = Path(__file__).parent / 'skills_catalog'
NAME = re.compile(r'^[a-z0-9](?:[a-z0-9-]{0,62}[a-z0-9])?$')
SLASH = re.compile(r'^\s*/([a-z0-9][a-z0-9-]{0,63})(?=\s|$)', re.IGNORECASE)
MAX_BODY = 40_000
MAX_DESCRIPTION = 1024
MAX_TITLE = 60
MAX_OWN = 50
MAX_FILE = 512 * 1024
ACTIVE_HOURS = 6
TOOL_NAME = 'use_skill'

SCHEMA = '''CREATE TABLE IF NOT EXISTS uony_skills(
    user_id uuid NOT NULL, name text NOT NULL, title text NOT NULL, description text NOT NULL, body text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, name));
CREATE TABLE IF NOT EXISTS uony_skill_prefs(
    user_id uuid NOT NULL, name text NOT NULL, enabled boolean NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY (user_id, name));
CREATE TABLE IF NOT EXISTS uony_skill_uses(
    user_id uuid NOT NULL, request_id uuid NOT NULL, thread_id text NOT NULL, name text NOT NULL,
    title text NOT NULL, created_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY (user_id, request_id, name));
CREATE INDEX IF NOT EXISTS uony_skill_uses_thread ON uony_skill_uses(user_id, thread_id, created_at)'''
_ready: set[str] = set()


class SkillError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def ensure_schema(database) -> None:
    """Crea las tablas la primera vez en este proceso (CREATE … IF NOT EXISTS, bajo un candado, en su propia
    transacción: así una petición que luego falle no deja el proceso creyendo que existen)."""
    key = repr(sorted((getattr(database, 'config', None) or {}).items()))
    if key in _ready:
        return
    with database.connect() as c:
        c.execute('SELECT pg_advisory_xact_lock(71072171)')
        for statement in SCHEMA.split(';'):
            c.execute(statement)
    _ready.add(key)


def _title_of(name: str) -> str:
    return name.replace('-', ' ').capitalize()


def parse(text: str) -> dict:
    """SKILL.md → {name, title, description, body}. Errores en español llano."""
    if not isinstance(text, str) or not text.strip():
        raise SkillError(422, 'skill_empty', 'El archivo está vacío.')
    text = text.lstrip('\ufeff').replace('\r\n', '\n')
    match = re.match(r'^---\n(.*?)\n---\n?(.*)$', text, re.DOTALL)
    if not match:
        raise SkillError(422, 'skill_header', 'Falta la cabecera de la skill (entre dos líneas ---, con name y description).')
    try:
        header = yaml.safe_load(match.group(1)) or {}
    except yaml.YAMLError:
        raise SkillError(422, 'skill_header', 'No se puede leer la cabecera de la skill.') from None
    if not isinstance(header, dict):
        raise SkillError(422, 'skill_header', 'La cabecera de la skill debe tener name y description.')
    name = str(header.get('name') or '').strip().lower()
    description = ' '.join(str(header.get('description') or '').split())
    metadata = header.get('metadata') if isinstance(header.get('metadata'), dict) else {}
    title = ' '.join(str(header.get('title') or metadata.get('title') or '').split()) or _title_of(name)
    body = match.group(2).strip()
    if not NAME.match(name):
        raise SkillError(422, 'skill_name', 'El name debe ir en minúsculas, con números y guiones (por ejemplo ficha-amazon).')
    if not description:
        raise SkillError(422, 'skill_description', 'Falta la description: una frase que diga cuándo usar la skill.')
    if len(description) > MAX_DESCRIPTION:
        raise SkillError(422, 'skill_description', 'La description es demasiado larga (máximo 1024 caracteres).')
    if not body:
        raise SkillError(422, 'skill_body', 'La skill no tiene instrucciones debajo de la cabecera.')
    if len(body) > MAX_BODY:
        raise SkillError(422, 'skill_body', 'Las instrucciones son demasiado largas (máximo 40.000 caracteres).')
    return {'name': name, 'title': title[:MAX_TITLE], 'description': description, 'body': body}


def parse_upload(filename: str, data: bytes) -> dict:
    """Un SKILL.md suelto o un .zip con la carpeta de la skill (como en Claude). Los .md/.txt del zip van como anexos."""
    if len(data) > MAX_FILE:
        raise SkillError(413, 'skill_too_big', 'El archivo es demasiado grande (máximo 512 KB).')
    if (filename or '').lower().endswith('.zip'):
        try:
            archive = zipfile.ZipFile(io.BytesIO(data))
        except zipfile.BadZipFile:
            raise SkillError(422, 'skill_zip', 'El .zip no se puede abrir.') from None
        files = [i for i in archive.infolist() if not i.is_dir() and not i.filename.startswith('__MACOSX')]
        if sum(i.file_size for i in files) > 4 * MAX_FILE:
            raise SkillError(413, 'skill_too_big', 'El contenido del .zip es demasiado grande.')
        main = sorted((i for i in files if Path(i.filename).name == 'SKILL.md'), key=lambda i: i.filename.count('/'))
        if not main:
            raise SkillError(422, 'skill_missing', 'El .zip no tiene un archivo SKILL.md.')
        skill = parse(archive.read(main[0]).decode('utf-8', 'replace'))
        root = str(Path(main[0].filename).parent)
        for item in files:
            if item is main[0] or Path(item.filename).suffix.lower() not in ('.md', '.txt'):
                continue
            annex = archive.read(item).decode('utf-8', 'replace').strip()
            label = item.filename[len(root) + 1:] if root != '.' and item.filename.startswith(root + '/') else item.filename
            if annex and len(skill['body']) + len(annex) + 80 <= MAX_BODY:
                skill['body'] += f'\n\n## Anexo: {label}\n\n{annex}'
        return skill
    try:
        text = data.decode('utf-8')
    except UnicodeDecodeError:
        raise SkillError(422, 'skill_encoding', 'El archivo debe ser de texto (SKILL.md o .zip).') from None
    return parse(text)


@lru_cache(maxsize=1)
def catalog() -> tuple[dict, ...]:
    """Las skills de Uonify, del repositorio (leídas una vez por proceso)."""
    skills = []
    for path in sorted(CATALOG_DIR.glob('*/SKILL.md')):
        skill = parse(path.read_text(encoding='utf-8'))
        skills.append({**skill, 'origin': 'uonify'})
    return tuple(skills)


def available(c, user_id) -> list[dict]:
    """Todas las skills de la cuenta (Uonify + propias) con enabled; sin las instrucciones."""
    prefs = {r['name']: r['enabled'] for r in c.execute(
        'SELECT name,enabled FROM uony_skill_prefs WHERE user_id=%s', (user_id,)).fetchall()}
    own = c.execute('''SELECT name,title,description,updated_at FROM uony_skills WHERE user_id=%s
        ORDER BY created_at''', (user_id,)).fetchall()
    items = [{'name': s['name'], 'title': s['title'], 'description': s['description'], 'origin': 'uonify'}
             for s in catalog()]
    items += [{'name': r['name'], 'title': r['title'], 'description': r['description'], 'origin': 'own',
               'updatedAt': r['updated_at'].isoformat()} for r in own]
    return [{**item, 'enabled': prefs.get(item['name'], True)} for item in items]


def enabled_with_body(c, user_id) -> list[dict]:
    on = {item['name'] for item in available(c, user_id) if item['enabled']}
    own = {r['name']: dict(r) for r in c.execute(
        'SELECT name,title,description,body FROM uony_skills WHERE user_id=%s', (user_id,)).fetchall()}
    skills = [dict(s) for s in catalog() if s['name'] in on]
    skills += [{**own[name], 'origin': 'own'} for name in own if name in on]
    return skills


def save_own(c, user_id, skill: dict) -> dict:
    if any(s['name'] == skill['name'] for s in catalog()):
        raise SkillError(409, 'skill_reserved', f'Ya hay una skill de Uonify que se llama «{skill["name"]}». Cambia el name.')
    exists = c.execute('SELECT 1 FROM uony_skills WHERE user_id=%s AND name=%s', (user_id, skill['name'])).fetchone()
    count = c.execute('SELECT count(*) AS n FROM uony_skills WHERE user_id=%s', (user_id,)).fetchone()['n']
    if not exists and count >= MAX_OWN:
        raise SkillError(409, 'skill_limit', 'Has llegado al máximo de 50 skills propias. Borra alguna antes.')
    c.execute('''INSERT INTO uony_skills(user_id,name,title,description,body) VALUES(%s,%s,%s,%s,%s)
        ON CONFLICT(user_id,name) DO UPDATE SET title=excluded.title,description=excluded.description,
        body=excluded.body,updated_at=now()''',
              (user_id, skill['name'], skill['title'], skill['description'], skill['body']))
    c.execute('''INSERT INTO uony_skill_prefs(user_id,name,enabled) VALUES(%s,%s,true)
        ON CONFLICT(user_id,name) DO UPDATE SET enabled=true,updated_at=now()''', (user_id, skill['name']))
    return next(item for item in available(c, user_id) if item['name'] == skill['name'])


def set_enabled(c, user_id, name: str, enabled: bool) -> dict:
    item = next((i for i in available(c, user_id) if i['name'] == name), None)
    if item is None:
        raise SkillError(404, 'skill_not_found', 'Esa skill no existe.')
    c.execute('''INSERT INTO uony_skill_prefs(user_id,name,enabled) VALUES(%s,%s,%s)
        ON CONFLICT(user_id,name) DO UPDATE SET enabled=excluded.enabled,updated_at=now()''',
              (user_id, name, bool(enabled)))
    return {**item, 'enabled': bool(enabled)}


def delete_own(c, user_id, name: str) -> None:
    if any(s['name'] == name for s in catalog()):
        raise SkillError(409, 'skill_uonify', 'Las skills de Uonify no se borran: puedes desactivarlas.')
    if not c.execute('DELETE FROM uony_skills WHERE user_id=%s AND name=%s RETURNING name', (user_id, name)).fetchone():
        raise SkillError(404, 'skill_not_found', 'Esa skill no existe.')
    c.execute('DELETE FROM uony_skill_prefs WHERE user_id=%s AND name=%s', (user_id, name))


def body_of(c, user_id, name: str) -> str:
    if any(s['name'] == name for s in catalog()):
        return next(s['body'] for s in catalog() if s['name'] == name)
    row = c.execute('SELECT body FROM uony_skills WHERE user_id=%s AND name=%s', (user_id, name)).fetchone()
    if not row:
        raise SkillError(404, 'skill_not_found', 'Esa skill no existe.')
    return row['body']


def _exists(c) -> bool:
    """Lecturas tolerantes: sin la tabla (proceso que aún no la creó) no hay usos, y la transacción sigue sana."""
    return bool(c.execute("SELECT to_regclass('uony_skill_uses') AS t").fetchone()['t'])


def slash_name(text: str) -> str | None:
    match = SLASH.match(text or '')
    return match.group(1).lower() if match else None


def thread_active(c, user_id, thread_id: str) -> str | None:
    """La última skill usada en esta conversación en las últimas horas: sigue activa para «sigue»."""
    if not _exists(c):
        return None
    row = c.execute(f'''SELECT name FROM uony_skill_uses WHERE user_id=%s AND thread_id=%s
        AND created_at > now() - interval '{ACTIVE_HOURS} hours' ORDER BY created_at DESC LIMIT 1''',
                    (user_id, thread_id)).fetchone()
    return row['name'] if row else None


def record_uses(c, user_id, request_id, thread_id: str, used: list[dict]) -> None:
    if not used:
        return
    for skill in used:
        c.execute('''INSERT INTO uony_skill_uses(user_id,request_id,thread_id,name,title) VALUES(%s,%s,%s,%s,%s)
            ON CONFLICT DO NOTHING''', (user_id, request_id, thread_id, skill['name'], skill['title']))


def uses_by_request(c, user_id, request_ids) -> dict[str, list[str]]:
    """{request_id: [títulos]} para pintar «Skill: …» bajo la respuesta."""
    ids = [str(r) for r in request_ids]
    if not ids or not _exists(c):
        return {}
    rows = c.execute('''SELECT request_id,title FROM uony_skill_uses WHERE user_id=%s AND request_id=ANY(%s::uuid[])
        ORDER BY created_at''', (user_id, ids)).fetchall()
    found: dict[str, list[str]] = {}
    for row in rows:
        found.setdefault(str(row['request_id']), []).append(row['title'])
    return found
