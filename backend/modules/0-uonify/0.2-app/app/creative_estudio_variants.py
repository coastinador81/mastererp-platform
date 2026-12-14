"""Versiones de la próxima pieza: x1, x2, x3 o x4 (boceto v3 de Estudio, 12-12-2026).

Como en el boceto, el cliente elige en los ajustes de la próxima pieza cuántas versiones quiere de la misma imagen o
del mismo vídeo. El motor crea una pieza por cotización, así que cada versión es una cotización propia del mismo
brief, con su `issue_request_id` estable (el mismo turno y la misma versión dan la misma cotización). La tarjeta del
turno lleva la primera como `quoteId`; las demás se guardan aquí (tabla creative_estudio_variants, creada en tiempo de
ejecución: la tarjeta del turno no admite claves nuevas sin migración, restricción de la 148) y la tarjeta las lee con
GET /api/uony/estudio/pieces/{quoteId}/variants. «Crear las N» autoriza cada una con el clic del cliente, igual que hoy
(«Crear» sigue siendo client_explicit, una autorización por cotización).

Solo imagen, vídeo desde texto y vídeo de un plano. Voz, música y montaje no tienen versiones.
"""
from __future__ import annotations

from dataclasses import replace
from uuid import NAMESPACE_URL, UUID, uuid5

from fastapi import APIRouter, HTTPException, Request

from .onboarding import require_user

VARIANT_ATTRIBUTES = ('text_video', 'text_image', 'shot_video')
MAX_VARIANTS = 4
_DDL = '''CREATE TABLE IF NOT EXISTS creative_estudio_variants(
    user_id uuid NOT NULL, quote_id uuid NOT NULL, variant_quote_id uuid NOT NULL, number smallint NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY (user_id, quote_id, number))'''
_ready = {'table': False}


def _table(c) -> None:
    if not _ready['table']:
        c.execute(_DDL)
        _ready['table'] = True


def save_variants(c, user_id, quote_id: str, variants: list[str]) -> None:
    """Guarda las versiones 2..N de la cotización del turno (idempotente: el mismo turno, las mismas filas)."""
    if not variants:
        return
    _table(c)
    for number, variant in enumerate(variants, start=2):
        c.execute('''INSERT INTO creative_estudio_variants(user_id, quote_id, variant_quote_id, number)
                     VALUES (%s, %s, %s, %s) ON CONFLICT (user_id, quote_id, number) DO NOTHING''',
                  (str(user_id), quote_id, variant, number))


def load_variants(c, user_id, quote_id: str) -> list[str]:
    _table(c)
    rows = c.execute('''SELECT variant_quote_id FROM creative_estudio_variants
                        WHERE user_id=%s AND quote_id=%s ORDER BY number''', (str(user_id), quote_id)).fetchall()
    return [str(row['variant_quote_id']) for row in rows]


def variant_request_id(request_id, number: int) -> str:
    """El request_id de la versión `number` (2..4) del turno: estable, distinto del de la primera."""
    return str(uuid5(NAMESPACE_URL, f'uonify:estudio-variant:{request_id}:{number}'))


def _total(price: str, count: int) -> str:
    from decimal import Decimal
    return str((Decimal(price) * count).quantize(Decimal('0.01')))


def variants_reply(reply: str, price: str | None, count: int) -> str:
    """El texto del turno con las versiones: el precio es de cada una y «Crear las N» las crea todas."""
    if count <= 1:
        return reply
    reply = reply.replace('pulsa «Crear»', f'pulsa «Crear las {count}»')
    if not price:
        return reply + f' Son {count} versiones.'
    total = _total(price, count).replace('.', ',')
    return reply + f' Son {count} versiones: cada una cuesta como máximo lo mismo, ≈ {total} € las {count}.'


def with_variants(context, outcome, *, count: int, commit):
    """Cotiza las versiones 2..count. `commit(tool, request_id)` cotiza otra vez el mismo brief. Devuelve el resultado
    del turno (con el texto de las versiones) y las cotizaciones de las versiones.

    Sin tarjeta con precio no hay versiones (sin cotización no se puede crear ninguna). Una versión que no cotiza se
    omite: la tarjeta ofrece las que sí tienen precio."""
    if not isinstance(count, int) or count <= 1 or outcome is None:
        return outcome, []
    card = outcome.card
    if not isinstance(card, dict) or not card.get('quoteId'):
        return outcome, []
    tool = next((getattr(context, name) for name in VARIANT_ATTRIBUTES
                 if getattr(getattr(context, name, None), 'prepared', None) is not None), None)
    if tool is None:
        return outcome, []
    extras = []
    for number in range(2, min(count, MAX_VARIANTS) + 1):
        other = commit(tool, variant_request_id(card['quoteId'], number))
        quote = other.card.get('quoteId') if other is not None and isinstance(other.card, dict) else None
        if quote and quote != card['quoteId'] and quote not in extras:
            extras.append(quote)
    if not extras:
        return outcome, []
    return replace(outcome, reply=variants_reply(outcome.reply, card.get('maxEur'), 1 + len(extras))), extras


def routes(settings, database):
    router = APIRouter(prefix='/api/uony/estudio')

    @router.get('/pieces/{quote_id}/variants')
    def get_variants(quote_id: str, request: Request):
        """Las otras versiones de esa pieza (solo lectura, sin coste). Solo las del propio cliente."""
        try:
            quote = str(UUID(quote_id))
        except (ValueError, TypeError):
            raise HTTPException(404, detail={'error': 'not_found'}) from None
        with database.connect() as c:
            user = require_user(c, request)
            return {'quoteId': quote, 'variants': load_variants(c, user['id'], quote)}

    return router
