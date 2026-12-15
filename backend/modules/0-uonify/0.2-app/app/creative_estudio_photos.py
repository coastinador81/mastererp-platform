"""Fotos del cliente para usar como referencia en el Estudio (11-12-2026, «como en Flow»).

El cliente sube las fotos reales de su producto con el «+» del chat (ruta de subida del Estudio, que las
registra como inputs PROPIOS y verificados en creative_owned_inputs). Uony las ve numeradas con
`list_estudio_photos` y las pasa por número a `prepare_image` (referencePhotos), que genera la imagen a partir
de ellas (Nano Banana con 1-14 referencias GCS). Card-safe: al modelo solo le llega el número y la hora de
subida; la identidad GCS (bucket, nombre, generación, sha256) no sale del servidor.
"""
from __future__ import annotations

from dataclasses import dataclass

from .creative_media_limits import VOICES
from .creative_image_references import ImageGcsReference

MAX_PHOTOS = 14
# Solo lo que subió el cliente: nunca una pieza generada ni un vídeo.
_CLIENT_ORIGINS = ('upload', 'product_photo')


@dataclass(frozen=True)
class ClientPhoto:
    number: int
    asset_id: str
    reference: ImageGcsReference
    uploaded_at: object


# 12-12: una foto que el cliente vuelve a adjuntar ya existía (el Estudio deduplica por contenido y devuelve la fila
# antigua). Para que cuente como reciente y tenga número, se apunta cuándo se adjuntó por última vez. Tabla creada en
# tiempo de ejecución (el repositorio de migraciones no es accesible desde aquí).
_SEEN_DDL = """CREATE TABLE IF NOT EXISTS creative_estudio_photo_seen(
    user_id uuid NOT NULL, input_id uuid NOT NULL, seen_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, input_id))"""
_seen_ready = {'table': False}


def _seen_table(c) -> None:
    if not _seen_ready['table']:
        c.execute(_SEEN_DDL)
        _seen_ready['table'] = True


def mark_photos_seen(c, user, input_ids) -> None:
    """El cliente acaba de adjuntar estas fotos: pasan a ser las más recientes (y a tener número)."""
    ids = [str(i) for i in dict.fromkeys(input_ids or ())]
    if not ids:
        return
    _seen_table(c)
    for input_id in ids:
        c.execute("""INSERT INTO creative_estudio_photo_seen(user_id, input_id) VALUES (%s, %s)
                     ON CONFLICT (user_id, input_id) DO UPDATE SET seen_at=now()""", (str(user['id']), input_id))


def client_photos(c, user) -> tuple[ClientPhoto, ...]:
    """Las últimas MAX_PHOTOS fotos propias y vigentes del cliente, de la más antigua (1) a la más reciente. Cuenta
    como fecha la de subida o, si la volvió a adjuntar después, la de esa última vez."""
    _seen_table(c)
    rows = c.execute(
        """SELECT i.id, i.sha256, i.mime_type, i.byte_size, i.storage_bucket, i.storage_name, i.storage_generation,
                  GREATEST(i.created_at, COALESCE(s.seen_at, i.created_at)) AS created_at
             FROM creative_owned_inputs i
             LEFT JOIN creative_estudio_photo_seen s ON s.user_id=i.user_id AND s.input_id=i.id
            WHERE i.user_id=%s AND i.kind='image' AND i.authorization_state='allowed' AND i.origin = ANY(%s)
            ORDER BY 8 DESC LIMIT %s""",
        (str(user['id']), list(_CLIENT_ORIGINS), MAX_PHOTOS)).fetchall()
    photos = []
    for number, row in enumerate(reversed(rows), 1):
        photos.append(ClientPhoto(
            number, str(row['id']),
            ImageGcsReference(f"gs://{row['storage_bucket']}/{row['storage_name']}", row['mime_type'],
                              row['byte_size'], row['sha256'], row['storage_generation']),
            row.get('created_at')))
    return tuple(photos)


def photos_by_number(c, user, numbers) -> tuple[ClientPhoto, ...]:
    """Las fotos pedidas, en el orden pedido. Un número que no existe → ValueError (fail-closed)."""
    available = {photo.number: photo for photo in client_photos(c, user)}
    chosen = []
    for number in numbers:
        if number not in available:
            raise ValueError('La foto pedida no existe.')
        chosen.append(available[number])
    return tuple(chosen)


TOOL_NAME = 'list_estudio_photos'
DECLARATION = {
    'name': TOOL_NAME,
    'description': (
        'Lista, numeradas, las fotos que el cliente ha subido al chat (las de su producto), de la más antigua (1) a '
        'la más reciente, y también sus Elementos (@nombre). Úsalo antes de prepare_image cuando el cliente adjunte '
        'fotos o pida usar las suyas, y pasa sus números en referencePhotos. Con esta lectura basta: no llames también '
        'a list_estudio_elements. Solo lee; no crea ni gasta.'),
    'parameters': {'type': 'OBJECT', 'properties': {}},
}


def list_photos_result(c, user) -> dict:
    photos = client_photos(c, user)
    return {'photos': [
        {'number': photo.number,
         'uploadedAt': photo.uploaded_at.strftime('%d-%m %H:%M') if hasattr(photo.uploaded_at, 'strftime') else ''}
        for photo in photos],
        'note': 'Las fotos más recientes son las de número más alto.' if photos else
                'El cliente aún no ha subido fotos: pídele que las adjunte con el botón + del chat.'}


# ---------------------------------------------------------------------------------------------------------------
# Elementos del Estudio (11-12-2026, decisión del dueño): las referencias viven en Elementos (Personaje, Producto u
# objeto, Lugar), cada uno con sus fotos y un nombre que el cliente cita en el chat con @. Uony pasa esos nombres en
# `elements` de prepare_image y sus fotos entran como referencia, como en Flow. Estilo no se usa: la luz, el ángulo y la
# cámara van en la indicación de cada plano.
ELEMENT_TYPES = {'character': 'Personaje', 'product': 'Producto u objeto', 'place': 'Lugar'}
MAX_ELEMENTS = 6


def element_handle(name: str) -> str:
    """El nombre con el que se cita el elemento en el chat: @ y el nombre sin espacios."""
    return '@' + ''.join(str(name).split()).lstrip('@')


def _key(value: str) -> str:
    return ''.join(ch for ch in str(value).lower() if ch.isalnum())


@dataclass(frozen=True)
class ElementPhotos:
    handle: str
    kind: str
    photos: tuple[ClientPhoto, ...]


def list_elements(c, user) -> list[dict]:
    rows = c.execute(
        """SELECT e.id, e.type, e.name, e.voice_prebuilt_id, count(r.input_id) AS photos
             FROM creative_elements e
             LEFT JOIN creative_element_references r ON r.user_id=e.user_id AND r.element_id=e.id
            WHERE e.user_id=%s AND e.type = ANY(%s)
            GROUP BY e.id, e.type, e.name, e.voice_prebuilt_id ORDER BY e.name""",
        (str(user['id']), list(ELEMENT_TYPES))).fetchall()
    # Paso 5 (15-12-2026): un Personaje con voz la trae, para que Uony la use en su voz en off.
    return [{'handle': element_handle(r['name']), 'type': ELEMENT_TYPES[r['type']], 'photos': int(r['photos'] or 0),
             **({'voice': r['voice_prebuilt_id']} if r['type'] == 'character' and r.get('voice_prebuilt_id') in VOICES
                else {})}
            for r in rows]


def elements_by_handle(c, user, handles) -> tuple[ElementPhotos, ...]:
    """Los elementos citados (con o sin @, sin importar mayúsculas ni espacios) y sus fotos propias y vigentes.
    Uno que no existe, repetido o sin fotos → ValueError (fail-closed; nunca se inventa el producto)."""
    rows = c.execute(
        """SELECT id, type, name FROM creative_elements WHERE user_id=%s AND type = ANY(%s)""",
        (str(user['id']), list(ELEMENT_TYPES))).fetchall()
    by_key: dict[str, list[dict]] = {}
    for row in rows:
        by_key.setdefault(_key(row['name']), []).append(row)
    chosen, seen = [], set()
    for handle in handles:
        key = _key(handle)
        matches = by_key.get(key) or []
        if not key or key in seen or len(matches) != 1:
            raise ValueError('Elemento no encontrado o ambiguo.')
        seen.add(key)
        element = matches[0]
        refs = c.execute(
            """SELECT o.id, o.sha256, o.mime_type, o.byte_size, o.storage_bucket, o.storage_name,
                      o.storage_generation, o.created_at
                 FROM creative_element_references r
                 JOIN creative_owned_inputs o ON o.user_id=r.user_id AND o.id=r.input_id
                WHERE r.user_id=%s AND r.element_id=%s AND o.kind='image' AND o.authorization_state='allowed'
                ORDER BY r.position""",
            (str(user['id']), str(element['id']))).fetchall()
        if not refs:
            raise ValueError('El elemento no tiene fotos.')
        photos = tuple(ClientPhoto(
            0, str(row['id']),
            ImageGcsReference(f"gs://{row['storage_bucket']}/{row['storage_name']}", row['mime_type'],
                              row['byte_size'], row['sha256'], row['storage_generation']),
            row.get('created_at')) for row in refs)
        chosen.append(ElementPhotos(element_handle(element['name']), ELEMENT_TYPES[element['type']], photos))
    return tuple(chosen)


ELEMENTS_TOOL_NAME = 'list_estudio_elements'
ELEMENTS_DECLARATION = {
    'name': ELEMENTS_TOOL_NAME,
    'description': (
        'Lista los Elementos del Estudio del cliente (personajes, productos u objetos y lugares), cada uno con su '
        'nombre @ y su número de fotos. Cuando el cliente cite un @nombre, pásalo en elements de prepare_image para '
        'que sus fotos hagan de referencia y salga idéntico. Devuelve también las fotos numeradas del cliente: con esta '
        'lectura basta, no llames también a list_estudio_photos. Un Personaje puede traer voice (Kore, Aoede, Charon o '
        'Puck): si la voz en off la dice ese personaje, usa esa voz en prepare_voiceover. Solo lee; no crea ni gasta.'),
    'parameters': {'type': 'OBJECT', 'properties': {}},
}


class EstudioPhotosTools:
    """Lectura de las fotos del cliente. Cerrada hasta que el worker la habilita (turno escrito y lista piloto)."""

    def __init__(self, database, user):
        self.database, self.user = database, user
        self.enabled = False

    def enable(self, settings, user) -> None:
        self.enabled = str(user['id']) in getattr(settings, 'creative_upload_pilot_user_ids', ())

    def call(self, args, tool: str = TOOL_NAME) -> dict:
        if args not in ({}, None):
            return {'error': 'invalid_tool', 'message': 'Esta consulta no recibe argumentos.'}
        if not self.enabled:
            return {'error': 'not_available', 'message': 'El Estudio no está disponible en esta conversación.'}
        # 12-12: las dos lecturas devuelven fotos y Elementos juntos. Un turno solo tiene tres llamadas al modelo; si
        # Uony gastaba una en cada lectura, no le quedaba ninguna para preparar la imagen.
        with self.database.connect() as c:
            elements = list_elements(c, self.user)
            photos = list_photos_result(c, self.user)
        return {**photos, 'elements': elements,
                'elementsNote': '' if elements else
                'El cliente aún no tiene Elementos: puede crearlos en Estudio → Elementos con sus fotos.',
                'next': 'Ya tienes fotos y Elementos: no hace falta otra lectura; prepara la pieza.'}
