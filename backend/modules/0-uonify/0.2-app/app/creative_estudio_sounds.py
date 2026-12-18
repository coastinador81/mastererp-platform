"""Elementos de sonido de Estudio (18-12-2026, decisión del dueño): Voces y Músicas reutilizables con @.

Una VOZ es una voz de ElevenLabs de la cuenta en uso (la de Uonify o la que el cliente conectó en Nexus):
  * elegida de las voces de la cuenta (source 'library'), o
  * CLONADA al momento a partir de 1-5 audios que el cliente sube, marcando que tiene los derechos
    (source 'clone', rights_confirmed_at obligatorio).
Una MÚSICA es una pieza de música ya creada y lista del cliente (source 'piece', piece_quote_id): se puede poner en
cualquier proyecto y Uony la reconoce por su nombre.
Un PERSONAJE puede llevar una de estas voces (tabla de enlace): Uony la usa cuando habla ese personaje.

Tablas creadas por la API al primer uso (ensure_schema). El nombre es único por cliente entre sonidos (sin contar
mayúsculas); los elementos con fotos tienen su propia lista.
"""
from __future__ import annotations

from uuid import UUID

SCHEMA = """
CREATE TABLE IF NOT EXISTS creative_estudio_sounds (
  id uuid PRIMARY KEY,
  user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  kind text NOT NULL CHECK (kind IN ('voice','music')),
  name text NOT NULL,
  source text NOT NULL CHECK (source IN ('library','clone','piece')),
  account_mode text NOT NULL DEFAULT 'uonify' CHECK (account_mode IN ('uonify','own')),
  provider_voice_id text,
  piece_quote_id uuid,
  description text NOT NULL DEFAULT '',
  rights_confirmed_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now(),
  CHECK ((kind='voice' AND provider_voice_id IS NOT NULL AND piece_quote_id IS NULL)
      OR (kind='music' AND piece_quote_id IS NOT NULL AND provider_voice_id IS NULL)),
  CHECK (source <> 'clone' OR rights_confirmed_at IS NOT NULL)
);
CREATE UNIQUE INDEX IF NOT EXISTS creative_estudio_sounds_name
  ON creative_estudio_sounds (user_id, lower(btrim(name)));
CREATE TABLE IF NOT EXISTS creative_estudio_character_voices (
  user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  element_id uuid NOT NULL,
  sound_id uuid NOT NULL REFERENCES creative_estudio_sounds(id) ON DELETE CASCADE,
  PRIMARY KEY (user_id, element_id)
);
"""
_ready: set[str] = set()
MAX_NAME = 120
MAX_SAMPLES = 5
MAX_SAMPLE_BYTES = 10 * 1024 * 1024
# Firmas mínimas de audio aceptado para clonar (el tipo del navegador debe casar con los bytes).
AUDIO_MIMES = {
    'audio/mpeg': (b'ID3', b'\xff\xfb', b'\xff\xf3', b'\xff\xf2'),
    'audio/mp3': (b'ID3', b'\xff\xfb', b'\xff\xf3', b'\xff\xf2'),
    'audio/wav': (b'RIFF',), 'audio/x-wav': (b'RIFF',), 'audio/wave': (b'RIFF',),
    'audio/mp4': (b'\x00\x00\x00',), 'audio/x-m4a': (b'\x00\x00\x00',), 'audio/m4a': (b'\x00\x00\x00',),
    'audio/webm': (b'\x1a\x45\xdf\xa3',), 'audio/ogg': (b'OggS',), 'audio/flac': (b'fLaC',),
}


class SoundError(Exception):
    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def ensure_schema(database) -> None:
    key = repr(sorted((getattr(database, 'config', None) or {}).items()))
    if key in _ready:
        return
    with database.connect() as c:
        c.execute('SELECT pg_advisory_xact_lock(71072182)')
        c.execute(SCHEMA)
    _ready.add(key)


def clean_name(value) -> str:
    name = value.strip() if isinstance(value, str) else ''
    if not 1 <= len(name) <= MAX_NAME or not name.isprintable():
        raise SoundError(422, 'sound_invalid', 'Escribe un nombre de 1 a 120 caracteres.')
    return name.lstrip('@').strip() or name


def audio_sample_ok(mime: str, data: bytes) -> bool:
    signatures = AUDIO_MIMES.get((mime or '').split(';')[0].strip().lower())
    return bool(signatures) and bool(data) and data.startswith(signatures)


def name_free(c, user_id: str, name: str, *, except_id=None) -> None:
    row = c.execute(
        """SELECT id FROM creative_estudio_sounds WHERE user_id=%s AND lower(btrim(name))=lower(btrim(%s))""",
        (user_id, name)).fetchone()
    if row and str(row['id']) != str(except_id):
        raise SoundError(409, 'sound_name_taken', 'Ya tienes una voz o una música con ese nombre.')


def _uuid(value, code='sound_not_found', message='Esa voz o música no existe.') -> UUID:
    try:
        return UUID(str(value))
    except (ValueError, TypeError):
        raise SoundError(404, code, message) from None


def public(row) -> dict:
    out = {'id': str(row['id']), 'kind': row['kind'], 'name': row['name'], 'source': row['source'],
           'description': row['description'] or '', 'createdAt': row['created_at'].isoformat()}
    if row['kind'] == 'voice':
        out['voiceId'] = row['provider_voice_id']
        out['account'] = row['account_mode']
    else:
        out['quoteId'] = str(row['piece_quote_id'])
    if row.get('characters') is not None:
        out['characters'] = list(row['characters'])
    return out


def list_sounds(c, user_id: str) -> list[dict]:
    rows = c.execute(
        """SELECT s.*, coalesce(array_agg(e.name ORDER BY e.name) FILTER (WHERE e.name IS NOT NULL), '{}') AS characters
           FROM creative_estudio_sounds s
           LEFT JOIN creative_estudio_character_voices v ON v.user_id=s.user_id AND v.sound_id=s.id
           LEFT JOIN creative_elements e ON e.user_id=v.user_id AND e.id=v.element_id
           WHERE s.user_id=%s GROUP BY s.id ORDER BY s.kind DESC, lower(s.name)""", (user_id,)).fetchall()
    return [public(row) for row in rows]


def sound_row(c, user_id: str, sound_id):
    row = c.execute('SELECT * FROM creative_estudio_sounds WHERE user_id=%s AND id=%s',
                    (user_id, str(_uuid(sound_id)))).fetchone()
    if not row:
        raise SoundError(404, 'sound_not_found', 'Esa voz o música no existe.')
    return row


def insert_voice(c, user_id: str, *, sound_id: UUID, name: str, source: str, account_mode: str, voice_id: str,
                 description: str = '', rights: bool = False) -> dict:
    name_free(c, user_id, name)
    row = c.execute(
        """INSERT INTO creative_estudio_sounds
             (id,user_id,kind,name,source,account_mode,provider_voice_id,description,rights_confirmed_at)
           VALUES (%s,%s,'voice',%s,%s,%s,%s,%s, CASE WHEN %s THEN now() END) RETURNING *""",
        (str(sound_id), user_id, name, source, account_mode, voice_id, description[:200], rights)).fetchone()
    return public(row)


def insert_music(c, user_id: str, *, sound_id: UUID, name: str, quote_id: str, description: str = '') -> dict:
    name_free(c, user_id, name)
    row = c.execute(
        """INSERT INTO creative_estudio_sounds (id,user_id,kind,name,source,piece_quote_id,description)
           VALUES (%s,%s,'music',%s,'piece',%s,%s) RETURNING *""",
        (str(sound_id), user_id, name, quote_id, description[:200])).fetchone()
    return public(row)


def rename(c, user_id: str, sound_id, name: str) -> dict:
    row = sound_row(c, user_id, sound_id)
    name_free(c, user_id, name, except_id=row['id'])
    row = c.execute('UPDATE creative_estudio_sounds SET name=%s WHERE user_id=%s AND id=%s RETURNING *',
                    (name, user_id, row['id'])).fetchone()
    return public(row)


def delete(c, user_id: str, sound_id):
    """Borra el sonido y su enlace con personajes. Devuelve la fila borrada (para limpiar un clonado)."""
    row = sound_row(c, user_id, sound_id)
    c.execute('DELETE FROM creative_estudio_sounds WHERE user_id=%s AND id=%s', (user_id, row['id']))
    return row


def set_character_voice(c, user_id: str, element_id, sound_id) -> None:
    """Pone (o quita con sound_id None) la voz de un Personaje. Solo personajes; la voz debe ser una VOZ propia."""
    element = c.execute('SELECT id,type FROM creative_elements WHERE user_id=%s AND id=%s',
                        (user_id, str(_uuid(element_id, 'element_not_found', 'Ese elemento no existe.')))).fetchone()
    if not element:
        raise SoundError(404, 'element_not_found', 'Ese elemento no existe.')
    if element['type'] != 'character':
        raise SoundError(422, 'element_not_character', 'Solo un Personaje puede tener voz.')
    if sound_id is None:
        c.execute('DELETE FROM creative_estudio_character_voices WHERE user_id=%s AND element_id=%s',
                  (user_id, element['id']))
        return
    sound = sound_row(c, user_id, sound_id)
    if sound['kind'] != 'voice':
        raise SoundError(422, 'sound_not_voice', 'Elige una voz, no una música.')
    c.execute(
        """INSERT INTO creative_estudio_character_voices (user_id,element_id,sound_id) VALUES (%s,%s,%s)
           ON CONFLICT (user_id,element_id) DO UPDATE SET sound_id=EXCLUDED.sound_id""",
        (user_id, element['id'], sound['id']))


def character_voices(c, user_id: str) -> dict[str, dict]:
    """{element_id: {soundId, name, voiceId}} de los personajes con voz propia."""
    rows = c.execute(
        """SELECT v.element_id, s.id, s.name, s.provider_voice_id FROM creative_estudio_character_voices v
           JOIN creative_estudio_sounds s ON s.user_id=v.user_id AND s.id=v.sound_id WHERE v.user_id=%s""",
        (user_id,)).fetchall()
    return {str(r['element_id']): {'soundId': str(r['id']), 'name': r['name'], 'voiceId': r['provider_voice_id']}
            for r in rows}
