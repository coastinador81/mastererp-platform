"""Aprobar por chat (decisión del dueño, 17-12-2026): «si Uony me presenta el presupuesto y yo se lo apruebo en el
chat, eso ya es aprobado y no tengo que dar clic a la tarjeta de crear».

Sustituye la regla del 02-12-2026 (solo el clic en «Crear» creaba; un «sí» escrito solo recordaba pulsar «Crear»).

Cómo funciona, sin abrir otra puerta del dinero:
1. Uony llama a `approve_estudio_pieces` cuando el último mensaje del cliente acepta de forma clara el precio que ya le
   presentó. La herramienta solo LEE: busca las tarjetas «Para crear» de turnos anteriores de este hilo cuya cotización
   sigue vigente (`quoted`, la misma lectura que la tarjeta) y las anota en el turno.
2. finish() guarda esas cotizaciones con el turno (tabla `uony_estudio_chat_approvals`, creada en tiempo de ejecución,
   como las variantes) y la respuesta del turno las lleva en `estudioApproval.quoteIds`.
3. El navegador del cliente, al recibir esa respuesta, hace en cada tarjeta lo mismo que su clic en «Crear»
   (authorize + confirmación client_explicit con la sesión del cliente). El gasto sigue pasando por la misma ruta del
   cliente; el modelo no tiene ninguna herramienta que autorice ni confirme.

Solo valen cotizaciones de turnos ANTERIORES (las de este turno se cotizan después, en finish()) y solo durante
`FRESH_FOR` desde el turno, para que un historial viejo no ponga nada en marcha al recargar.
D-PROTECCIÓN: al modelo solo van cuántas piezas y de qué tipo, en español; nunca ids ni importes.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import UUID

from .creative_clips_only_clip_status import quote_job_status
from .creative_clips_only_plan_bootstrap import estudio_clip_thread_id
from .creative_estudio_progress_tool import _kind

TOOL_NAME = 'approve_estudio_pieces'
FRESH_FOR = timedelta(minutes=15)
_CARDS = 12          # tarjetas recientes del hilo que se miran
_MAX_PIECES = 12     # tope de piezas aprobadas en un turno

DECLARATION = {
    'name': TOOL_NAME,
    'description': (
        'Pon en marcha las piezas del Estudio cuyo precio ya le presentaste al cliente, cuando su ÚLTIMO mensaje lo '
        'acepta de forma clara («sí», «vale», «adelante», «apruebo», «créala»). Es su orden aprobada: equivale a '
        'pulsar «Crear» en la tarjeta. No la uses si duda, pide un cambio, pregunta algo o no habla de esas piezas. '
        'scope «last»: la última tarjeta «Para crear» (con todas sus versiones); «all»: todas las que siguen '
        'esperando aprobación en esta conversación. Después di en una frase que las pones en marcha y que en su '
        'tarjeta verá cómo van; nunca digas que ya están creadas.'),
    'parameters': {'type': 'OBJECT', 'properties': {
        'scope': {'type': 'STRING', 'enum': ['last', 'all'],
                  'description': '«last» (la última tarjeta) o «all» (todas las pendientes).'}},
        'required': ['scope']},
}

_DDL = '''CREATE TABLE IF NOT EXISTS uony_estudio_chat_approvals(
    user_id uuid NOT NULL, request_id uuid NOT NULL, thread_id text NOT NULL, quote_ids jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY (user_id, request_id))'''


def _uuid(value) -> str | None:
    try:
        return str(UUID(str(value)))
    except (ValueError, TypeError):
        return None


def pending_quotes(c, user, thread_id: str, scope: str, now: datetime) -> list[dict]:
    """Las cotizaciones vigentes de las tarjetas «Para crear» de este hilo (la última o todas), más nuevas primero,
    con sus versiones. Solo lee."""
    from .creative_estudio_variants import load_variants
    cards = c.execute(
        """SELECT estudio_card->>'quoteId' AS quote_id FROM uony_requests
           WHERE user_id=%s AND thread_id=%s AND status='success' AND estudio_card->>'kind'='plan'
             AND estudio_card->>'quoteId' IS NOT NULL
           ORDER BY created_at DESC LIMIT %s""",
        (str(user['id']), thread_id, _CARDS)).fetchall()
    clip_thread = estudio_clip_thread_id(thread_id)
    found, seen = [], set()
    for card in cards:
        first = _uuid(card['quote_id'])
        if not first or first in seen:
            continue
        group = []
        for quote_id in [first, *load_variants(c, user['id'], first)]:
            if quote_id in seen:
                continue
            seen.add(quote_id)
            row = c.execute(
                '''SELECT id, expires_at, quote_snapshot FROM creative_execution_quotes
                   WHERE user_id=%s AND id=%s AND thread_id=%s''',
                (str(user['id']), quote_id, clip_thread)).fetchone()
            if row and quote_job_status(c, user, row, now)['status'] == 'quoted':
                group.append({'quoteId': quote_id, 'kind': _kind(row['quote_snapshot'])})
        found.extend(group)
        if scope == 'last' and group:
            break
    return found[:_MAX_PIECES]


class EstudioChatApproval:
    """La herramienta del turno. Cerrada hasta que el worker la habilita (turno escrito y lista piloto)."""

    def __init__(self, database, user, thread_id):
        self.database, self.user = database, user
        self.thread_id = thread_id if isinstance(thread_id, str) and thread_id else None
        self.enabled = False
        self.approved: list[str] = []

    def enable(self, settings, user) -> None:
        self.enabled = str(user['id']) in getattr(settings, 'creative_upload_pilot_user_ids', ())

    def call(self, args) -> dict:
        scope = (args or {}).get('scope') if isinstance(args, dict) else None
        if scope not in ('last', 'all') or set(args) - {'scope'}:
            return {'error': 'invalid_tool', 'message': 'scope tiene que ser «last» o «all».'}
        if not self.enabled or not self.thread_id:
            return {'error': 'not_available', 'message': 'El Estudio no está disponible en esta conversación.'}
        with self.database.connect() as c:
            pieces = pending_quotes(c, self.user, self.thread_id, scope, datetime.now(timezone.utc))
        if not pieces:
            return {'error': 'nothing_pending',
                    'message': ('No hay ninguna pieza esperando aprobación con su precio vigente. Si caducó, '
                                'prepárala de nuevo para que vea el precio.')}
        self.approved = list(dict.fromkeys([*self.approved, *(p['quoteId'] for p in pieces)]))[:_MAX_PIECES]
        kinds: dict[str, int] = {}
        for piece in pieces:
            kinds[piece['kind']] = kinds.get(piece['kind'], 0) + 1
        return {'approved': len(pieces), 'pieces': kinds,
                'note': 'Se ponen en marcha en sus tarjetas ahora mismo; aún no están creadas.'}


def save(c, user_id, request_id, thread_id: str, quote_ids: list[str]) -> None:
    """Guarda con el turno las cotizaciones aprobadas por chat (idempotente)."""
    if not quote_ids:
        return
    from psycopg.types.json import Jsonb
    c.execute(_DDL)  # Solo en un turno que aprueba: crea la tabla la primera vez.
    c.execute('''INSERT INTO uony_estudio_chat_approvals(user_id, request_id, thread_id, quote_ids)
                 VALUES (%s, %s, %s, %s) ON CONFLICT (user_id, request_id) DO NOTHING''',
              (str(user_id), str(request_id), thread_id, Jsonb(list(quote_ids))))


def approval_of(c, user_id, request_id) -> dict | None:
    """`estudioApproval` de la respuesta del turno, solo mientras está fresca (FRESH_FOR)."""
    # Sin tabla aún (nadie ha aprobado por chat en esta base) no hay nada que leer: nunca se crea al leer, para no
    # meter DDL en cada consulta del estado de una petición.
    if not c.execute("SELECT to_regclass('uony_estudio_chat_approvals') AS t").fetchone()['t']:
        return None
    row = c.execute('''SELECT quote_ids, created_at FROM uony_estudio_chat_approvals
                       WHERE user_id=%s AND request_id=%s''', (str(user_id), str(request_id))).fetchone()
    if not row or datetime.now(timezone.utc) - row['created_at'] > FRESH_FOR:
        return None
    ids = [q for q in (row['quote_ids'] or []) if _uuid(q)]
    return {'quoteIds': ids} if ids else None


# Un «sí» corto y claro (17-12-2026, prueba en ai-dev): Gemini, con «sí, adelante», volvió a preparar la misma imagen en
# vez de llamar a la herramienta. Un mensaje que SOLO acepta (sin cambios ni preguntas) se resuelve en el servidor, sin
# llamar al modelo: se aprueban las tarjetas pendientes y la respuesta es fija. Lo demás sigue yendo a Uony.
_STRONG = frozenset('si vale ok okay adelante dale venga apruebo aprobado aprobada acuerdo hazlo hazla creala crealo '
                    'crealas crealos perfecto procede confirmo confirmado lanzala lanzalo ponla ponlo crea '
                    'adelantes'.split())
_FILLER = frozenset('de me encaja gusta todo todas todos bien esta por favor porfa porfavor y pues listo en marcha '
                    'las los la lo ya mismo eso con ello va claro genial crear dos ambas'.split())
_ALL = frozenset('todas todos ambas dos'.split())


def _words(text: str) -> list[str]:
    import re
    import unicodedata
    plain = ''.join(ch for ch in unicodedata.normalize('NFD', text.lower()) if unicodedata.category(ch) != 'Mn')
    return re.findall(r'[a-zñ]+', plain)


def plain_acceptance(text) -> str | None:
    """'last' o 'all' si el mensaje solo acepta («sí», «vale, adelante», «sí, créalas todas»); si no, None."""
    if not isinstance(text, str) or '?' in text or '¿' in text:
        return None
    words = _words(text)
    if not words or len(words) > 6 or 'no' in words:
        return None
    if not any(word in _STRONG for word in words) or any(word not in _STRONG | _FILLER for word in words):
        return None
    return 'all' if any(word in _ALL for word in words) else 'last'


def quick_reply(tool: EstudioChatApproval, text) -> str | None:
    """La respuesta fija del turno si el mensaje solo acepta y hay piezas esperando; si no, None (responde Uony)."""
    scope = plain_acceptance(text)
    if scope is None or not tool.enabled or not tool.thread_id:
        return None
    result = tool.call({'scope': scope})
    count = result.get('approved') or 0
    if not count:
        return None
    return ('Perfecto, la pongo en marcha. En su tarjeta verás cómo va.' if count == 1 else
            f'Perfecto, pongo en marcha las {count}. En sus tarjetas verás cómo van.')
