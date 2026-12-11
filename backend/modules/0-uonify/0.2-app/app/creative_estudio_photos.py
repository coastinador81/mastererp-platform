"""Fotos del cliente para usar como referencia en el Estudio (11-12-2026, «como en Flow»).

El cliente sube las fotos reales de su producto con el «+» del chat (ruta de subida del Estudio, que las
registra como inputs PROPIOS y verificados en creative_owned_inputs). Uony las ve numeradas con
`list_estudio_photos` y las pasa por número a `prepare_image` (referencePhotos), que genera la imagen a partir
de ellas (Nano Banana con 1-14 referencias GCS). Card-safe: al modelo solo le llega el número y la hora de
subida; la identidad GCS (bucket, nombre, generación, sha256) no sale del servidor.
"""
from __future__ import annotations

from dataclasses import dataclass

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


def client_photos(c, user) -> tuple[ClientPhoto, ...]:
    """Las últimas MAX_PHOTOS fotos propias y vigentes del cliente, de la más antigua (1) a la más reciente."""
    rows = c.execute(
        """SELECT id, sha256, mime_type, byte_size, storage_bucket, storage_name, storage_generation, created_at
             FROM creative_owned_inputs
            WHERE user_id=%s AND kind='image' AND authorization_state='allowed' AND origin = ANY(%s)
            ORDER BY created_at DESC LIMIT %s""",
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
        'la más reciente. Úsalo antes de prepare_image cuando el cliente adjunte fotos o pida usar las suyas, y pasa '
        'sus números en referencePhotos. Solo lee; no crea ni gasta.'),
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


class EstudioPhotosTools:
    """Lectura de las fotos del cliente. Cerrada hasta que el worker la habilita (turno escrito y lista piloto)."""

    def __init__(self, database, user):
        self.database, self.user = database, user
        self.enabled = False

    def enable(self, settings, user) -> None:
        self.enabled = str(user['id']) in getattr(settings, 'creative_upload_pilot_user_ids', ())

    def call(self, args) -> dict:
        if args not in ({}, None):
            return {'error': 'invalid_tool', 'message': 'Esta consulta no recibe argumentos.'}
        if not self.enabled:
            return {'error': 'not_available', 'message': 'El Estudio no está disponible en esta conversación.'}
        with self.database.connect() as c:
            return list_photos_result(c, self.user)
