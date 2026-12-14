"""Carpetas ordenadas del Estudio en el Google Cloud del cliente (decisión del dueño, 11-12-2026).

El dueño no quiere «una carpeta por archivo». Cada pieza terminada se archiva, además, en una carpeta por tipo en
la raíz de SU bucket, con un nombre legible sacado del título de la pieza y la fecha:

    video/animacion-kheledautomatic-atardecer_2026-12-11.mp4
    imagen/kheled-automatic-sobre-roca_2026-12-11.jpg
    voz/…  musica/…  montaje/…

La copia canónica (``creative/users/{dueño}/assets/{asset}/{sha256}.{ext}``) NO se toca: de ella dependen la
adopción auditada, las revisiones y el reuso como entrada (montaje, vídeo desde imagen). La copia ordenada es la que
ve el cliente: «Abrir carpeta en Cloud» abre su carpeta de tipo y «Descargar» usa su nombre.

Idempotente sin base de datos: la copia lleva en su metadata ``uonifyJob`` y ``sha256``; antes de copiar se busca en
la carpeta de tipo un objeto de ese trabajo con ese sha256. Copia create-only (``ifGenerationMatch=0``): si el nombre
ya es de otra pieza se prueba ``-2``, ``-3``…; si lo ganó otra petición del MISMO trabajo, se reutiliza.
"""
from __future__ import annotations

import re
import unicodedata
from datetime import datetime
from urllib.parse import quote
from zoneinfo import ZoneInfo

from .creative_storage_contracts import StorageReceipt

FOLDERS = ('video', 'imagen', 'voz', 'musica', 'montaje')
_EXTENSIONS = {'video/mp4': 'mp4', 'image/png': 'png', 'image/jpeg': 'jpg', 'image/webp': 'webp',
               'audio/mpeg': 'mp3', 'audio/wav': 'wav', 'audio/x-wav': 'wav', 'audio/mp4': 'm4a'}
_DEFAULT_SLUG = {'video': 'video', 'imagen': 'imagen', 'voz': 'voz-en-off', 'musica': 'musica',
                 'montaje': 'montaje'}
_MAX_SLUG = 60
_MAX_TRIES = 20
_API = 'https://storage.googleapis.com/storage/v1'
_TZ = ZoneInfo('Europe/Madrid')


class CloudFilesError(Exception):
    """No se pudo archivar la pieza en su carpeta ordenada (el canónico sigue intacto)."""


def type_folder(role: str | None, mime_type: str) -> str:
    """Carpeta de tipo por el rol de la revisión y su mime."""
    role = (role or '').lower()
    if 'montage' in role or 'montaje' in role or 'craft' in role:
        return 'montaje'
    if mime_type.startswith('image/'):
        return 'imagen'
    if mime_type.startswith('audio/'):
        return 'musica' if 'music' in role else 'voz'
    return 'video'


def slug(title: str | None, folder: str) -> str:
    """Título en minúsculas, sin acentos ni símbolos, palabras unidas por guiones."""
    text = unicodedata.normalize('NFKD', title or '').encode('ascii', 'ignore').decode('ascii').lower()
    text = re.sub(r'[^a-z0-9]+', '-', text).strip('-')
    if len(text) > _MAX_SLUG:
        text = text[:_MAX_SLUG].rsplit('-', 1)[0] or text[:_MAX_SLUG]
    return text.strip('-') or _DEFAULT_SLUG.get(folder, 'pieza')


def organized_name(folder: str, title: str | None, day: str, mime_type: str, ordinal: int = 1) -> str:
    if folder not in FOLDERS or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', day) or ordinal < 1:
        raise CloudFilesError('Nombre ordenado no válido.')
    extension = _EXTENSIONS.get(mime_type, 'bin')
    suffix = '' if ordinal == 1 else f'-{ordinal}'
    return f'{folder}/{slug(title, folder)}_{day}{suffix}.{extension}'


def today() -> str:
    return datetime.now(_TZ).date().isoformat()


def _mine(item: dict, job_id: str, receipt: StorageReceipt) -> bool:
    metadata = item.get('metadata') if isinstance(item, dict) else None
    return (isinstance(metadata, dict) and metadata.get('uonifyJob') == job_id
            and metadata.get('sha256') == receipt.sha256)


def _find(http, headers: dict, receipt: StorageReceipt, folder: str, job_id: str) -> str | None:
    page = None
    for _ in range(50):
        params = {'prefix': f'{folder}/', 'fields': 'items(name,metadata),nextPageToken', 'maxResults': '1000'}
        if page:
            params['pageToken'] = page
        response = http.get(f'{_API}/b/{quote(receipt.bucket, safe="")}/o', params=params,
                            headers=headers, timeout=(10, 30))
        if response.status_code != 200:
            raise CloudFilesError(f'list http={response.status_code}')
        body = response.json()
        for item in body.get('items') or ():
            if _mine(item, job_id, receipt):
                return item['name']
        page = body.get('nextPageToken')
        if not page:
            return None
    return None


def _owner_of(http, headers: dict, bucket: str, name: str, job_id: str, receipt: StorageReceipt) -> bool:
    response = http.get(f'{_API}/b/{quote(bucket, safe="")}/o/{quote(name, safe="")}',
                        params={'fields': 'name,metadata'}, headers=headers, timeout=(10, 30))
    return response.status_code == 200 and _mine(response.json(), job_id, receipt)


def _copy(http, headers: dict, receipt: StorageReceipt, name: str, job_id: str) -> bool:
    """Copia create-only del canónico a ``name``. True = creada; False = el nombre ya existía."""
    endpoint = (f'{_API}/b/{quote(receipt.bucket, safe="")}/o/{quote(receipt.name, safe="")}'
                f'/rewriteTo/b/{quote(receipt.bucket, safe="")}/o/{quote(name, safe="")}')
    # Sin `name` en el cuerpo: GCS lo rechaza con 400 «required» (visto el 11-12 en la adopción).
    body = {'contentType': receipt.mime_type, 'cacheControl': 'private, no-store',
            'metadata': {'sha256': receipt.sha256, 'uonifyJob': job_id}}
    params = {'sourceGeneration': str(receipt.generation), 'ifSourceGenerationMatch': str(receipt.generation),
              'ifGenerationMatch': '0'}
    for _ in range(100):
        response = http.post(endpoint, params=params, json=body, headers=headers, timeout=(10, 60))
        if response.status_code == 412:
            return False
        if response.status_code != 200:
            raise CloudFilesError(f'rewrite http={response.status_code}')
        result = response.json()
        if result.get('done') is True:
            return True
        token = result.get('rewriteToken')
        if not isinstance(token, str) or not token:
            raise CloudFilesError('rewrite sin token de continuación')
        params = {**params, 'rewriteToken': token}
    raise CloudFilesError('rewrite no terminó')


def ensure_organized_copy(http, token: str, receipt: StorageReceipt, *, job_id: str, role: str | None,
                          title: str | None, day: str | None = None) -> str:
    """Devuelve el nombre de la copia ordenada de la pieza, creándola si aún no existe."""
    if not isinstance(receipt, StorageReceipt) or not job_id:
        raise CloudFilesError('Pieza no válida.')
    headers = {'Authorization': f'Bearer {token}'}
    folder = type_folder(role, receipt.mime_type)
    found = _find(http, headers, receipt, folder, job_id)
    if found:
        return found
    day = day or today()
    for ordinal in range(1, _MAX_TRIES + 1):
        name = organized_name(folder, title, day, receipt.mime_type, ordinal)
        if _copy(http, headers, receipt, name, job_id):
            return name
        if _owner_of(http, headers, receipt.bucket, name, job_id, receipt):
            return name
    raise CloudFilesError('Sin nombre libre en la carpeta.')


def delete_piece_files(http, token: str, receipt: StorageReceipt, *, job_id: str, role: str | None) -> int:
    """Borra del bucket del cliente la copia ordenada de la pieza y su canónico. Devuelve cuántos borró.

    Con el borrado no definitivo del bucket, Google los guarda unos días por si el cliente se equivoca."""
    headers = {'Authorization': f'Bearer {token}'}
    names = []
    organized = _find(http, headers, receipt, type_folder(role, receipt.mime_type), job_id)
    if organized:
        names.append(organized)
    names.append(receipt.name)
    deleted = 0
    for name in names:
        response = http.delete(f'{_API}/b/{quote(receipt.bucket, safe="")}/o/{quote(name, safe="")}',
                               headers=headers, timeout=(10, 30))
        if response.status_code in (200, 204):
            deleted += 1
        elif response.status_code != 404:
            raise CloudFilesError(f'delete http={response.status_code}')
    return deleted
