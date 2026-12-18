"""Estado de todas las piezas de la Biblioteca del Estudio en UNA lectura (pruebas de ai-dev, 17-12-2026).

Antes la Biblioteca pedía `GET .../creative-clips/quotes/{quote_id}/job` una vez por pieza (unas 40 a la vez al abrir
Estudio, de 3 a 9 s cada una): las piezas iban apareciendo de una en una. Aquí se lee lo mismo para hasta
`MAX_ITEMS` piezas con una sola conexión y una sola sesión. Solo lectura: no muta, no despacha, no gasta.

Mismas reglas que la ruta de una pieza: sesión del dueño (nunca del cuerpo), allowlist piloto, hilo Estudio dedicado
y cotización del usuario EN ese hilo. Una pieza que no cumple sale como `status_not_found`, sin tumbar las demás.
"""
from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request

from .creative_clips_only_clip_status import quote_job_status
from .creative_clips_only_plan_bootstrap import is_estudio_clip_thread
from .creative_clips_only_quote_route import _require_pilot
from .onboarding import require_user

MAX_ITEMS = 60
_SEPARATOR = '~'


def parse_items(raw: str) -> list[tuple[str, str]]:
    """`hilo~cotización,hilo~cotización`: pares únicos, en orden, con el tope de MAX_ITEMS."""
    pairs: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for chunk in (raw or '').split(','):
        thread_id, _, quote_id = chunk.strip().partition(_SEPARATOR)
        pair = (thread_id, quote_id)
        if not thread_id or not quote_id or pair in seen:
            continue
        seen.add(pair)
        pairs.append(pair)
    if len(pairs) > MAX_ITEMS:
        raise HTTPException(400, detail={'error': 'too_many_items', 'message': 'Demasiadas piezas a la vez.'})
    return pairs


def routes(settings, database):
    router = APIRouter(prefix='/api/uony/estudio')

    @router.get('/library/jobs')
    def library_jobs(request: Request, items: str = ''):
        pairs = parse_items(items)
        now = datetime.now(timezone.utc)
        out = []
        with database.connect() as c:
            user = require_user(c, request)
            _require_pilot(settings, user)
            for thread_id, quote_id in pairs:
                missing = {'threadId': thread_id, 'quoteId': quote_id, 'error': 'status_not_found'}
                try:
                    quote_uuid = str(UUID(quote_id))
                except (ValueError, TypeError):
                    out.append(missing)
                    continue
                if not is_estudio_clip_thread(thread_id):
                    out.append(missing)
                    continue
                row = c.execute(
                    '''SELECT id, expires_at, quote_snapshot FROM creative_execution_quotes
                       WHERE user_id=%s AND id=%s AND thread_id=%s''',
                    (str(user['id']), quote_uuid, thread_id)).fetchone()
                if not row:
                    out.append(missing)
                    continue
                out.append({'threadId': thread_id, **quote_job_status(c, user, row, now)})
        return {'items': out}

    return router
