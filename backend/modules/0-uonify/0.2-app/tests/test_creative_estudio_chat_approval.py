"""Aprobar por chat (dueño, 17-12-2026): un «sí» escrito al precio pone en marcha las tarjetas, como su «Crear»."""
from datetime import datetime, timedelta, timezone

from app import creative_estudio_chat_approval as approval

USER = {'id': '11111111-1111-4111-8111-111111111111'}
Q1, Q2, Q3 = ('aaaaaaaa-0000-4000-8000-00000000000%d' % n for n in (1, 2, 3))


class _Rows:
    def __init__(self, rows): self.rows = rows
    def fetchall(self): return self.rows
    def fetchone(self): return self.rows[0] if self.rows else None


class _Conn:
    """Tarjetas del hilo (más nueva primero) y cotizaciones de su hilo Estudio."""
    def __init__(self, cards, quotes):
        self.cards, self.quotes, self.saved = cards, quotes, None
    def execute(self, sql, params=()):
        if 'FROM uony_requests' in sql:
            return _Rows([{'quote_id': q} for q in self.cards])
        if 'FROM creative_execution_quotes' in sql:
            quote = self.quotes.get(params[1])
            return _Rows([{'id': params[1], 'expires_at': None, 'quote_snapshot': quote}] if quote else [])
        if 'INSERT INTO uony_estudio_chat_approvals' in sql:
            self.saved = params
        if 'to_regclass' in sql:
            return _Rows([{'t': 'uony_estudio_chat_approvals'}])
        if 'FROM uony_estudio_chat_approvals' in sql:
            return _Rows([self.saved_row] if getattr(self, 'saved_row', None) else [])
        return _Rows([])
    def __enter__(self): return self
    def __exit__(self, *exc): return False


class _Db:
    def __init__(self, conn): self.conn = conn
    def connect(self): return self.conn


def _setup(monkeypatch, states, variants=None):
    import app.creative_estudio_variants as variants_module
    monkeypatch.setattr(approval, 'quote_job_status', lambda c, u, row, now: {'status': states[row['id']]})
    monkeypatch.setattr(variants_module, 'load_variants', lambda c, u, q: (variants or {}).get(q, []))


def _tool(conn):
    tool = approval.EstudioChatApproval(_Db(conn), USER, 'hilo-1')
    tool.enabled = True
    return tool


def test_last_approves_the_latest_pending_card_with_its_versions(monkeypatch):
    _setup(monkeypatch, {Q1: 'quoted', Q2: 'quoted', Q3: 'quoted'}, {Q1: [Q2]})
    snapshot = {'execution': {'requestOperations': [{'kind': 'image_generation'}]}}
    tool = _tool(_Conn([Q1, Q3], {Q1: snapshot, Q2: snapshot, Q3: snapshot}))
    result = tool.call({'scope': 'last'})
    assert result['approved'] == 2 and result['pieces'] == {'imagen': 2}
    assert tool.approved == [Q1, Q2]
    assert Q1 not in str(result)  # al modelo nunca van ids


def test_all_skips_cards_already_created_or_expired(monkeypatch):
    _setup(monkeypatch, {Q1: 'ready', Q2: 'expired', Q3: 'quoted'})
    snap = {'execution': {'requestOperations': [{'kind': 'text_to_video'}]}}
    tool = _tool(_Conn([Q1, Q2, Q3], {Q1: snap, Q2: snap, Q3: snap}))
    assert tool.call({'scope': 'all'})['approved'] == 1 and tool.approved == [Q3]


def test_nothing_pending_and_bad_args_never_approve(monkeypatch):
    _setup(monkeypatch, {Q1: 'creating'})
    tool = _tool(_Conn([Q1], {Q1: {}}))
    assert tool.call({'scope': 'last'})['error'] == 'nothing_pending'
    assert tool.call({'scope': 'todo'})['error'] == 'invalid_tool'
    assert tool.call({'scope': 'all', 'quoteId': Q1})['error'] == 'invalid_tool'
    closed = approval.EstudioChatApproval(_Db(_Conn([Q1], {})), USER, 'hilo-1')
    assert closed.call({'scope': 'last'})['error'] == 'not_available'
    assert tool.approved == []


def test_the_turn_carries_the_approval_only_while_fresh(monkeypatch):
    conn = _Conn([], {})
    conn.saved_row = {'quote_ids': [Q1, 'no-es-un-id'], 'created_at': datetime.now(timezone.utc)}
    assert approval.approval_of(conn, USER['id'], Q2) == {'quoteIds': [Q1]}
    conn.saved_row = {'quote_ids': [Q1], 'created_at': datetime.now(timezone.utc) - timedelta(minutes=16)}
    assert approval.approval_of(conn, USER['id'], Q2) is None


def test_a_plain_yes_is_recognised_and_anything_else_goes_to_uony():
    for text in ('sí, adelante', 'Sí', 'vale', 'ok perfecto, hazlo', 'Adelante, créala', 'de acuerdo'):
        assert approval.plain_acceptance(text) == 'last', text
    assert approval.plain_acceptance('sí, créalas todas') == 'all'
    for text in ('no, mejor al atardecer', '¿cuánto cuesta?', 'sí pero con el segundero visible',
                 'perfecto deja activo el piloto automatico', 'vale, ¿y la música?', ''):
        assert approval.plain_acceptance(text) is None, text


def test_quick_reply_approves_and_answers_without_the_model(monkeypatch):
    _setup(monkeypatch, {Q1: 'quoted'})
    tool = _tool(_Conn([Q1], {Q1: {'execution': {'requestOperations': [{'kind': 'image_generation'}]}}}))
    assert approval.quick_reply(tool, 'sí, adelante').startswith('Perfecto, la pongo en marcha')
    assert tool.approved == [Q1]
    assert approval.quick_reply(_tool(_Conn([Q1], {Q1: {}})), 'cámbiala a horizontal') is None
    _setup(monkeypatch, {Q1: 'ready'})
    assert approval.quick_reply(_tool(_Conn([Q1], {Q1: {}})), 'sí') is None  # nada pendiente: responde Uony
