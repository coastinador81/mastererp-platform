"""Montaje del Estudio (11-12-2026): de las piezas LISTAS del hilo al evento «montaje» de la Lambda FilmCraft.

PURO: no lee la base, ni GCS, ni S3, ni llama a la Lambda. Recibe las piezas ya resueltas (sus bytes, sha256 y
duración medidos por el llamador) y las URL firmadas, y devuelve el evento que valida
lambdas/uonify-dev-montaje/contrato.py (mismos 7 comandos y mismo orden que craft_adapter._canonical_film_plan).

Regla de montaje (método de la dueña, sin IA de pago: montar no gasta tokens del cliente):
- V1: los clips y las imágenes, uno detrás de otro y en el orden que pide el cliente («alargar» = encadenar
  planos). Un clip dura lo que mide; una imagen, IMAGE_SECONDS.
- A1: la voz en off desde el segundo 0, recortada a la duración del vídeo si es más larga.
- A2: la música desde el segundo 0 y hasta el final del vídeo, más baja si hay voz, con fundido de salida.
- Lienzo: el del primer clip (16:9 1280×720 o 9:16 720×1280), 24 fps, MP4 H.264 con audio.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from uuid import UUID

TICKS = 254_016_000_000            # ticks por segundo de FilmCraft (craft_adapter.TICKS_PER_SECOND)
PROJECT = 'out/filmcraft/timeline.fcproj'
OUTPUT = 'out/filmcraft/final.mp4'
RECEIPT = 'recibo.json'
FPS = 24.0
IMAGE_SECONDS = 3.0
MAX_PIECES = 12
MAX_TOTAL_SECONDS = 180.0
MUSIC_DB_WITH_VOICE, MUSIC_DB_ALONE = -14.0, -4.0
FADE_SECONDS = 1.5
MIN_CLIP_SECONDS = 0.5
KINDS = ('video', 'image', 'voice', 'music')
EXTENSIONS = {'video': 'mp4', 'image_png': 'png', 'image_jpeg': 'jpg', 'voice': 'mp3', 'music': 'mp3'}
LIMITS = {'plazoSegundos': 900, 'salidaBytes': 512 << 20, 'ficheros': 512, 'hilos': 512}


class MontagePlanError(ValueError):
    """Fail-closed: con estas piezas no hay montaje válido. El texto es para el cliente."""


@dataclass(frozen=True)
class MontagePiece:
    """Una pieza LISTA del hilo, ya medida. `seconds` es su duración real (None en imágenes)."""
    asset_id: str
    kind: str                      # video | image | voice | music
    sha256: str
    byte_size: int
    extension: str                 # mp4 | png | jpg | mp3
    seconds: float | None = None
    width: int | None = None
    height: int | None = None
    trim_in: float | None = None   # Recortar (15-12-2026): tramo del clip que entra, en segundos de la fuente
    trim_out: float | None = None


def clip_span(piece: MontagePiece) -> tuple[float, float]:
    """El tramo [inicio, fin) del vídeo que entra en el montaje: entero o el recortado, dentro de lo que mide."""
    total = float(piece.seconds)
    start = min(max(float(piece.trim_in or 0.0), 0.0), total)
    end = total if piece.trim_out is None else min(max(float(piece.trim_out), 0.0), total)
    if end - start < MIN_CLIP_SECONDS:
        raise MontagePlanError('Un recorte deja la escena demasiado corta (mínimo medio segundo).')
    return start, end


def canonical(value) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _ticks(seconds: float) -> int:
    return max(1, round(seconds * TICKS))


def _check(pieces: tuple[MontagePiece, ...]) -> None:
    if not pieces or len(pieces) > MAX_PIECES:
        raise MontagePlanError(f'El montaje necesita entre 1 y {MAX_PIECES} piezas.')
    seen = set()
    for piece in pieces:
        if piece.kind not in KINDS:
            raise MontagePlanError('Esa pieza no se puede montar.')
        UUID(piece.asset_id)
        if piece.asset_id in seen:
            raise MontagePlanError('Cada pieza solo puede ir una vez en el montaje.')
        seen.add(piece.asset_id)
        if piece.kind != 'image' and not (isinstance(piece.seconds, (int, float)) and piece.seconds > 0):
            raise MontagePlanError('No se pudo medir la duración de una pieza.')
    if not any(piece.kind in ('video', 'image') for piece in pieces):
        raise MontagePlanError('Para montar hace falta al menos un vídeo o una imagen.')
    for kind in ('voice', 'music'):
        if sum(piece.kind == kind for piece in pieces) > 1:
            raise MontagePlanError('El montaje admite una sola voz en off y una sola música.')


def canvas(pieces: tuple[MontagePiece, ...]) -> tuple[int, int]:
    """El lienzo: vertical si la primera pieza visual es vertical; si no, 16:9 a 720p."""
    first = next(piece for piece in pieces if piece.kind in ('video', 'image'))
    if first.width and first.height and first.height > first.width:
        return 720, 1280
    return 1280, 720


def timeline(pieces: tuple[MontagePiece, ...]) -> tuple[list[dict], float]:
    """Las colocaciones (asset, pista, inicio, duración en s) y la duración total del vídeo."""
    _check(pieces)
    rows, cursor = [], 0.0
    for piece in pieces:
        if piece.kind == 'video':
            start, end = clip_span(piece)
            row = {'piece': piece, 'track': 'V1', 'start': cursor, 'seconds': end - start}
            if start > 0 or end < float(piece.seconds):
                row['source'] = (start, end)
            rows.append(row)
            cursor += end - start
        elif piece.kind == 'image':
            rows.append({'piece': piece, 'track': 'V1', 'start': cursor, 'seconds': IMAGE_SECONDS})
            cursor += IMAGE_SECONDS
    total = round(cursor, 6)
    if total > MAX_TOTAL_SECONDS:
        raise MontagePlanError('El montaje no puede pasar de 3 minutos.')
    for piece in pieces:
        if piece.kind == 'voice':
            rows.append({'piece': piece, 'track': 'A1', 'start': 0.0, 'seconds': min(float(piece.seconds), total)})
        elif piece.kind == 'music':
            rows.append({'piece': piece, 'track': 'A2', 'start': 0.0, 'seconds': min(float(piece.seconds), total)})
    return rows, total


def input_name(piece: MontagePiece) -> str:
    return f'{piece.asset_id}-r1.{piece.extension}'


def control_document(pieces: tuple[MontagePiece, ...], *, job_id: str) -> tuple[dict, float]:
    """El documento de control (los 7 comandos del adaptador) y la duración total en segundos."""
    rows, total = timeline(pieces)
    width, height = canvas(pieces)
    has_voice = any(piece.kind == 'voice' for piece in pieces)
    commands = [{'id': 'file.newSequence', 'params': {
        'name': 'UonifyCraft', 'width': width, 'height': height, 'fps': FPS, 'sampleRate': 48000,
        'video': 2, 'audio': 2}},
        {'id': 'media_import', 'params': {'paths': ['/work/inputs/' + input_name(piece) for piece in pieces]}}]
    for row in rows:
        audio = row['track'].startswith('A')
        params = {'item': f"asset:{row['piece'].asset_id}", 'track': row['track'], 'seconds': round(row['start'], 6),
                  'duration': _ticks(row['seconds']), 'video': not audio, 'audio': audio}
        if 'source' in row:
            # Recortar: el tramo de la fuente (sourceIn/sourceOut en ticks, lo admite el contrato de la Lambda).
            params['sourceIn'] = round(row['source'][0] * TICKS)
            params['sourceOut'] = round(row['source'][1] * TICKS)
            params['duration'] = params['sourceOut'] - params['sourceIn']
        commands.append({'id': 'timeline.place', 'params': params})
    music = next((row for row in rows if row['track'] == 'A2'), None)
    if music is not None:
        commands.append({'id': 'clip.audioGain', 'params': {
            'clips': [f"asset:{music['piece'].asset_id}"], 'mode': 'set',
            'db': MUSIC_DB_WITH_VOICE if has_voice else MUSIC_DB_ALONE}})
        end = music['seconds']
        if end > FADE_SECONDS * 2:
            for at, value in ((end - FADE_SECONDS, 0.0), (end, -60.0)):
                commands.append({'id': 'mixer.setKeyframe', 'params': {
                    'strip': 'A2', 'lane': 'volume', 'time': _ticks(at), 'value': value}})
    commands.extend((
        {'id': 'file.saveAs', 'params': {'path': '/work/' + PROJECT}},
        {'id': 'file.exportMedia', 'params': {
            'path': '/work/' + OUTPUT, 'format': 'h264', 'width': width, 'height': height, 'fps': FPS,
            'audio': True, 'hardwareEncoding': 'off', 'wait': True}}))
    plan = {'pieces': [[piece.asset_id, piece.kind, piece.sha256] for piece in pieces], 'commands': commands}
    document = {'schemaVersion': 1, 'jobId': job_id,
                'jobBindingSha256': sha256_hex(canonical({'montage': job_id, 'pieces': plan['pieces']})),
                'adapterPlanSha256': sha256_hex(canonical(plan)), 'commands': commands,
                'nativeProjectRelativePath': PROJECT, 'outputRelativePath': OUTPUT}
    return document, total


def montage_event(pieces: tuple[MontagePiece, ...], *, job_id: str, dispatch_id: str, attempt_id: str,
                  get_urls: dict[str, str], put_urls: dict[str, str]) -> tuple[dict, float]:
    """El evento «montaje» completo. `get_urls` por asset_id; `put_urls` por PROJECT, OUTPUT y RECEIPT."""
    document, total = control_document(pieces, job_id=job_id)
    inputs = [{'relativePath': input_name(piece), 'expectedSha256': piece.sha256, 'expectedBytes': piece.byte_size,
               'getUrl': get_urls[piece.asset_id], 'assetId': piece.asset_id} for piece in pieces]
    event = {'evento': 'montaje', 'dispatchId': dispatch_id, 'attemptId': attempt_id,
             'controlDocument': document, 'controlSha256': sha256_hex(canonical(document)), 'inputs': inputs,
             'expectedOutputs': [{'relativePath': path, 'putUrl': put_urls[path]}
                                 for path in (OUTPUT, PROJECT, RECEIPT)],
             'limites': dict(LIMITS)}
    return event, total
