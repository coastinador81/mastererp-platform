from dataclasses import dataclass
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.creative_estudio_variants import variant_request_id, variants_reply, with_variants


@dataclass(frozen=True)
class Outcome:
    reply: str
    card: dict | None


REPLY = ('Te propongo esta imagen: Reloj. Como máximo cuesta ≈ 0,09 € y lo paga tu proyecto de Google. '
         'Si te encaja, pulsa «Crear» en la tarjeta; si quieres cambiar algo, dímelo.')


def _context():
    return SimpleNamespace(text_video=SimpleNamespace(prepared=None), text_image=SimpleNamespace(prepared='brief'),
                           shot_video=SimpleNamespace(prepared=None))


def _card(quote):
    return {'kind': 'plan', 'threadId': 'estudio-clip-x', 'title': 'Reloj', 'maxEur': '0.09', 'quoteId': quote}


def test_three_versions_quote_the_same_brief_twice_more_and_list_them_on_the_card():
    first = str(uuid4())
    calls = []

    def commit(tool, request_id):
        calls.append((tool.prepared, request_id))
        return Outcome('otra', _card(str(uuid4())))

    result, variants = with_variants(_context(), Outcome(REPLY, _card(first)), count=3, commit=commit)
    assert [call[0] for call in calls] == ['brief', 'brief']
    assert calls[0][1] == variant_request_id(first, 2) and calls[1][1] == variant_request_id(first, 3)
    assert result.card == _card(first) and len(variants) == 2 and first not in variants
    assert 'pulsa «Crear las 3»' in result.reply and '≈ 0,27 € las 3' in result.reply


def test_one_version_or_no_price_changes_nothing():
    outcome = Outcome(REPLY, _card(str(uuid4())))
    assert with_variants(_context(), outcome, count=1, commit=lambda *_: pytest.fail('no')) == (outcome, [])
    unpriced = Outcome('sin precio', {**_card(None)})
    assert with_variants(_context(), unpriced, count=4, commit=lambda *_: pytest.fail('no')) == (unpriced, [])


def test_a_version_without_price_is_left_out():
    first = str(uuid4())
    outcome = Outcome(REPLY, _card(first))
    assert with_variants(_context(), outcome, count=2, commit=lambda *_: Outcome('fallo', None)) == (outcome, [])


def test_the_request_id_of_each_version_is_stable_and_distinct():
    assert variant_request_id('a', 2) == variant_request_id('a', 2) != variant_request_id('a', 3)


def test_reply_without_price_only_counts_versions():
    assert variants_reply('Pulsa algo.', None, 2) == 'Pulsa algo. Son 2 versiones.'


class _Rows:
    def __init__(self):
        self.rows = []

    def execute(self, sql, params=()):
        if sql.lstrip().startswith('INSERT'):
            key = params[:2] + (params[3],)
            if not any(row[:2] + (row[3],) == key for row in self.rows):
                self.rows.append(params)
        self.result = sorted((r for r in self.rows if sql.lstrip().startswith('SELECT') and r[:2] == params),
                             key=lambda r: r[3])
        return self

    def fetchall(self):
        return [{'variant_quote_id': row[2]} for row in self.result]


def test_versions_are_saved_once_and_read_in_order():
    from app.creative_estudio_variants import load_variants, save_variants
    c, user, quote = _Rows(), str(uuid4()), str(uuid4())
    variants = [str(uuid4()), str(uuid4())]
    save_variants(c, user, quote, variants)
    save_variants(c, user, quote, variants)
    assert load_variants(c, user, quote) == variants
    assert load_variants(c, str(uuid4()), quote) == []


def test_estudio_reads_can_run_together_in_one_model_response():
    from app.creative_estudio_photos import ELEMENTS_TOOL_NAME, TOOL_NAME
    from app.uony_adk_agent import LIVE_TEXT_TOOLS, PARALLEL_READ_TOOLS
    assert {TOOL_NAME, ELEMENTS_TOOL_NAME} <= PARALLEL_READ_TOOLS <= LIVE_TEXT_TOOLS
