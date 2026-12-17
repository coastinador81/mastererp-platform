"""Montaje del Estudio en el chat de Uony (11-12-2026): «Monta mis clips con la voz y la música».

Método de la dueña: alargar y postproducir con la suite de montaje (FilmCraft en la Lambda uonify-dev-montaje-medida),
sin IA de pago, para que el cliente no gaste tokens editando. Al cliente nunca se le nombra la suite.

1. Uony llama a `prepare_montage` con los números de las piezas LISTAS del hilo (los de get_estudio_progress), en el
   orden en que deben ir. La herramienta solo valida en memoria.
2. En `finish()`, con la conexión del turno, `commit` resuelve cada número a su trabajo listo (imagen, vídeo, voz o
   música), guarda el montaje en Redis (MontageStore) y devuelve la tarjeta «Para montar» con su id opaco en
   `quoteId` (el token de la acción, como en el resto de tarjetas; nunca se muestra).
3. El clic «Montar» del cliente llama a la ruta del montaje (creative_estudio_montage_route), que lo ejecuta y lo
   guarda en su Drive. Montar no tiene coste para el cliente.

D-PROTECCIÓN: al modelo solo van los números y el tipo de pieza en español; ni ids, ni rutas, ni la suite.
"""
from __future__ import annotations

import json
import logging
import os
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import NAMESPACE_URL, uuid5

from .creative_clips_only_clip_status import quote_job_status
from .creative_clips_only_drive_delivery_store import (ClipsOnlyDriveDeliveryStoreError,
                                                       clips_only_resolve_adopted_clip)
from .creative_clips_only_plan_bootstrap import estudio_clip_thread_id
from .creative_clips_only_quote_route import _PILOT_ONLY, _QUOTE_FAILED
from .creative_estudio_card import EstudioCardError, thread_fits_card, validate_estudio_card
from .creative_text_video_tool import _card_safe, _model_view

logger = logging.getLogger(__name__)

TOOL_NAME = 'prepare_montage'
PENDING_REPLY = 'Te preparo la tarjeta del montaje.'
FORMAT = 'Montaje'
_PIECES = 12                       # las mismas que lista get_estudio_progress
_KIND_OF_OPERATION = {'image_generation': 'image', 'voice_generation': 'voice', 'music_generation': 'music'}
_LABEL = {'video': 'Vídeo', 'image': 'Imagen', 'voice': 'Voz en off', 'music': 'Música'}
_MIMES = {'video': ('video/mp4',), 'image': ('image/png', 'image/jpeg'), 'voice': ('audio/mpeg',),
          'music': ('audio/mpeg',)}
_TTL = 30 * 24 * 3600
_USABLE = ('ready', 'generated_delivery_pending', 'generated_delivery_failed')

DECLARATION = {
    'name': TOOL_NAME,
    'description': (
        'Prepara UN montaje de las piezas del Estudio que ya están LISTAS en esta conversación: une los vídeos y las '
        'imágenes uno detrás de otro (así se alarga un vídeo o se monta un anuncio con varios planos) y les pone '
        'debajo la voz en off y la música. Consulta antes get_estudio_progress para saber los números de las piezas '
        'listas y pásalos en el orden en que deben verse. Como mucho una voz en off y una música. El cliente verá la '
        'tarjeta «Para montar» y el montaje solo empieza cuando pulsa «Montar». Montar no tiene coste.'),
    'parameters': {'type': 'OBJECT', 'properties': {
        'pieces': {'type': 'ARRAY', 'items': {'type': 'INTEGER'},
                   'description': 'Números de las piezas listas (los de get_estudio_progress), en orden. De 1 a 12.'},
        'titleEs': {'type': 'STRING', 'description': 'En español: título corto del montaje. De 3 a 80 caracteres.'},
        'summaryEs': {'type': 'STRING', 'description': 'En español: el montaje en una frase. De 8 a 120 caracteres.'},
    }, 'required': ['pieces', 'titleEs', 'summaryEs']},
}

_WRITTEN_ONLY = {'error': 'written_only', 'message': 'El montaje se prepara en el chat escrito.'}


class MontageStore:
    """Los montajes en Redis (la misma instancia que la caché de sesión de Uony). Una clave JSON por montaje."""

    def __init__(self, client=None):
        self._client = client

    def _redis(self):
        if self._client is None:
            url = os.environ.get('UONIFY_SESSION_REDIS_URL', '').strip()
            if not url:
                raise RuntimeError('Sin Redis para el montaje.')
            from redis import Redis
            self._client = Redis.from_url(url, socket_timeout=3, socket_connect_timeout=3)
        return self._client

    @staticmethod
    def key(montage_id: str) -> str:
        return f'uonify:estudio:montage:{montage_id}'

    def get(self, montage_id: str) -> dict | None:
        raw = self._redis().get(self.key(montage_id))
        return json.loads(raw) if raw else None

    def put(self, record: dict) -> None:
        self._redis().set(self.key(record['id']), json.dumps(record, separators=(',', ':')), ex=_TTL)

    def update(self, montage_id: str, **changes) -> dict | None:
        record = self.get(montage_id)
        if record is None:
            return None
        record.update(changes, updatedAt=time.time())
        self.put(record)
        return record

    def claim(self, montage_id: str, seconds: int) -> bool:
        """Un solo arranque a la vez por montaje (SET NX con caducidad)."""
        return bool(self._redis().set(self.key(montage_id) + ':run', '1', nx=True, ex=seconds))

    def release(self, montage_id: str) -> None:
        self._redis().delete(self.key(montage_id) + ':run')


@dataclass(frozen=True)
class MontageBrief:
    pieces: tuple[int, ...]
    titleEs: str
    summaryEs: str


def parse_montage_brief(args) -> MontageBrief:
    fields = {}
    if not isinstance(args, dict) or set(args) - {'pieces', 'titleEs', 'summaryEs'}:
        raise ValueError({'brief': 'not_allowed'})
    pieces = args.get('pieces')
    if not isinstance(pieces, list) or not 1 <= len(pieces) <= _PIECES:
        fields['pieces'] = 'invalid'
    elif any(type(item) is not int or not 1 <= item <= _PIECES for item in pieces) or len(set(pieces)) != len(pieces):
        fields['pieces'] = 'invalid'
    for name, low, high in (('titleEs', 3, 80), ('summaryEs', 8, 120)):
        value = args.get(name)
        if not isinstance(value, str) or not value.strip():
            fields[name] = 'missing'
        elif not low <= len(value.strip()) <= high:
            fields[name] = 'too_long' if len(value.strip()) > high else 'too_short'
    if fields:
        raise ValueError(fields)
    return MontageBrief(tuple(pieces), args['titleEs'].strip(), args['summaryEs'].strip())


def _piece_kind(snapshot) -> str:
    operations = ((snapshot or {}).get('execution') or {}).get('requestOperations') or []
    kind = operations[0].get('kind') if operations and isinstance(operations[0], dict) else None
    return _KIND_OF_OPERATION.get(kind, 'video')


def _scene_label(c, user: dict, quote_id) -> str | None:
    """«Escena 2 · Detalle de la esfera» si la pieza es de una escena de un proyecto (17-12: la tarjeta decía
    solo «Pieza 6», que no dice nada al cliente). Sin tabla de proyectos o sin escena: None (queda «Pieza N»)."""
    if not c.execute("SELECT to_regclass('creative_estudio_scene_pieces') AS t").fetchone()['t']:
        return None
    row = c.execute(
        '''SELECT s.position, s.title FROM creative_estudio_scene_pieces p
           JOIN creative_estudio_scenes s ON s.user_id=p.user_id AND s.id=p.scene_id
           WHERE p.user_id=%s AND p.quote_id::text=%s''', (str(user['id']), str(quote_id))).fetchone()
    return f"Escena {row['position']} · {row['title']}" if row else None


def link_to_project(c, user: dict, montage_id: str, pieces: list[dict]) -> None:
    """17-12 (la persona veía en Estudio las 4 escenas sueltas): si los planos del montaje que pidió Uony son
    escenas de UN proyecto, el vídeo unido queda en ese proyecto, como al pulsar «Unir» en su pantalla."""
    quotes = [piece['quoteId'] for piece in pieces if piece['kind'] in ('video', 'image') and piece.get('quoteId')]
    if not quotes or not c.execute("SELECT to_regclass('creative_estudio_scene_pieces') AS t").fetchone()['t']:
        return
    rows = c.execute(
        '''SELECT DISTINCT s.project_id FROM creative_estudio_scene_pieces p
           JOIN creative_estudio_scenes s ON s.user_id=p.user_id AND s.id=p.scene_id
           WHERE p.user_id=%s AND p.quote_id::text = ANY(%s)''', (str(user['id']), quotes)).fetchall()
    if len(rows) == 1:
        c.execute('UPDATE creative_estudio_projects SET montage_id=%s WHERE user_id=%s AND id=%s',
                  (montage_id, str(user['id']), rows[0]['project_id']))


def resolve_pieces(c, user: dict, thread_id: str, orders: tuple[int, ...], now: datetime) -> list[dict]:
    """Cada número → su trabajo LISTO y su tipo. Mismo orden que get_estudio_progress. Fail-closed."""
    rows = c.execute(
        '''SELECT id, expires_at, quote_snapshot FROM creative_execution_quotes
           WHERE user_id=%s AND thread_id=%s ORDER BY expires_at DESC LIMIT %s''',
        (str(user['id']), thread_id, _PIECES)).fetchall()
    rows = list(reversed(rows))
    pieces = []
    for order in orders:
        if not 1 <= order <= len(rows):
            raise LookupError(f'La pieza {order} no existe en esta conversación.')
        row = rows[order - 1]
        status = quote_job_status(c, user, row, now)
        # Basta con que la pieza exista en el almacén: la copia en su Drive puede ir aún pendiente.
        if status.get('status') not in _USABLE or not status.get('jobId'):
            raise LookupError(f'La pieza {order} todavía no está lista.')
        kind = _piece_kind(row['quote_snapshot'])
        try:
            adopted = clips_only_resolve_adopted_clip(c, user_id=str(user['id']), job_id=str(status['jobId']))
        except ClipsOnlyDriveDeliveryStoreError:
            raise LookupError(f'La pieza {order} no está disponible.') from None
        if adopted.receipt.mime_type not in _MIMES[kind]:
            raise LookupError(f'La pieza {order} no se puede montar.')
        pieces.append({'order': order, 'kind': kind, 'jobId': str(status['jobId']), 'quoteId': str(row['id']),
                       'label': _scene_label(c, user, row['id'])})
    visual = [piece for piece in pieces if piece['kind'] in ('video', 'image')]
    if not visual:
        raise LookupError('Para montar hace falta al menos un vídeo o una imagen lista.')
    for kind, label in (('voice', 'voz en off'), ('music', 'música')):
        if sum(piece['kind'] == kind for piece in pieces) > 1:
            raise LookupError(f'El montaje admite una sola {label}.')
    return pieces


def montage_card(card_thread: str, montage_id: str, title: str, summary: str, pieces: list[dict]) -> dict:
    visual = sum(piece['kind'] in ('video', 'image') for piece in pieces)
    card = {
        'kind': 'plan', 'threadId': card_thread, 'title': title,
        'meta': {'format': FORMAT, 'scenes': visual, 'resolution': '720p', 'engineLabel': 'Montaje de Uonify'},
        'scenes': [{'index': index, 'title': _LABEL[piece['kind']], 'subtitle': piece.get('label') or f"Pieza {piece['order']}"}
                   for index, piece in enumerate(pieces, start=1)],
        # La regla de la base (uony_estudio_card_valid) exige precio y token juntos: «0» = montar no cuesta nada.
        'maxEur': '0', 'quoteId': montage_id,
    }
    validate_estudio_card(card)
    return card


def montage_reply(summary: str, pieces: list[dict]) -> str:
    visual = sum(piece['kind'] in ('video', 'image') for piece in pieces)
    extras = [label for kind, label in (('voice', 'la voz en off'), ('music', 'la música'))
              if any(piece['kind'] == kind for piece in pieces)]
    under = f" con {' y '.join(extras)} debajo" if extras else ''
    text = summary if summary.endswith(('.', '!', '?', '…')) else summary + '.'
    shots = 'Un solo plano' if visual == 1 else f'Une {visual} planos seguidos'
    return (f'Te propongo este montaje: {text} {shots}{under}. Montar no tiene coste. '
            'Si te encaja, pulsa «Montar» en la tarjeta; si quieres otro orden, dímelo.')


@dataclass(frozen=True)
class MontageOutcome:
    reply: str
    card: dict | None


class MontageTools:
    """El montaje de este turno, preparado en memoria. Cerrado hasta que el worker lo habilita."""

    def __init__(self, thread_id, store: MontageStore | None = None):
        self.thread_id = thread_id if isinstance(thread_id, str) and thread_id else None
        self.enabled = False
        self.prepared: MontageBrief | None = None
        self.store = store or MontageStore()

    def enable(self, settings, user) -> None:
        self.enabled = str(user['id']) in getattr(settings, 'creative_upload_pilot_user_ids', ())

    def call(self, args, *, written: bool) -> dict:
        if not written:
            return dict(_WRITTEN_ONLY)
        if not self.enabled:
            return dict(_PILOT_ONLY)
        if not self.thread_id or not thread_fits_card(estudio_clip_thread_id(self.thread_id)):
            return dict(_QUOTE_FAILED)
        try:
            brief = parse_montage_brief(args)
        except ValueError as error:
            fields = error.args[0] if error.args and isinstance(error.args[0], dict) else {'brief': 'invalid'}
            return _model_view({'error': 'brief_invalid', 'fields': fields,
                                'message': 'Corrige los campos indicados y vuelve a prepararlo.'})
        card_thread = estudio_clip_thread_id(self.thread_id)
        unsafe = {field: 'not_allowed' for field in ('titleEs', 'summaryEs')
                  if not _card_safe(card_thread, getattr(brief, field))}
        if unsafe:
            return _model_view({'error': 'brief_invalid', 'fields': unsafe,
                                'message': 'Corrige los campos indicados y vuelve a prepararlo.'})
        if self.prepared is not None and self.prepared != brief:
            return {'error': 'one_piece', 'message': 'Este mensaje ya tiene un montaje preparado.'}
        self.prepared = brief
        return {'prepared': True, 'message': (
            'El montaje queda preparado. El servidor contestará al cliente con la tarjeta «Para montar». No digas '
            'que está montado: solo empieza cuando el cliente pulsa «Montar».')}

    def commit(self, c, *, settings, user, request_id) -> MontageOutcome | None:
        if self.prepared is None:
            return None
        brief = self.prepared
        card_thread = estudio_clip_thread_id(self.thread_id)
        try:
            pieces = resolve_pieces(c, user, card_thread, brief.pieces, datetime.now(timezone.utc))
        except LookupError as error:
            return MontageOutcome(f'{error} Cuando esté lista, pídeme el montaje de nuevo.', None)
        montage_id = str(uuid5(NAMESPACE_URL, f'uonify:estudio-montage:{request_id}'))
        try:
            card = montage_card(card_thread, montage_id, brief.titleEs, brief.summaryEs, pieces)
            self.store.put({'id': montage_id, 'userId': str(user['id']), 'threadId': self.thread_id,
                            'title': brief.titleEs, 'pieces': pieces, 'state': 'plan',
                            'createdAt': time.time(), 'updatedAt': time.time()})
        except EstudioCardError:
            logger.warning('montage sin tarjeta: error=card_unsafe')
            return MontageOutcome(_QUOTE_FAILED['message'], None)
        except Exception as error:  # Redis caído: sin tarjeta, con un texto honesto.
            logger.warning('montage sin tarjeta: error_class=%s', type(error).__name__)
            return MontageOutcome('No he podido preparar el montaje ahora. Pídemelo de nuevo en un momento.', None)
        link_to_project(c, user, montage_id, pieces)
        return MontageOutcome(montage_reply(brief.summaryEs, pieces), card)
