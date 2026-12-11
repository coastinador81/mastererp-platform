"""Relevo (11-12-2026): si Gemini 4 no empieza a responder en 8 s en la primera
llamada del turno, la misma llamada y el resto del turno van a Gemini 3.5 Flash."""
import asyncio
from types import SimpleNamespace

from app import uony_bounded_gemini as bg
from app.uony_call_policy import CallPolicy, StreamTimeout


class _Live:
    def allowed(self):
        return True

    def drop(self):
        return False


def _model(monkeypatch, behaviour):
    monkeypatch.setattr(bg, 'progressive', lambda: True)
    model = bg._BoundedGemini(model='gemini-4-carbon')
    usage = {'calls': 0, 'attemptedCalls': 0, 'totalTokenCount': 0}
    model.set_usage(usage, policy=CallPolicy.written('medium'), live=_Live())
    seen = []

    async def attempt(self, request, ordinal, attempt, started, first_chunk_ms=None):
        seen.append((request.model, first_chunk_ms))
        return behaviour(request, len(seen))
    monkeypatch.setattr(bg._BoundedGemini, '_attempt', attempt)
    return model, usage, seen


def _request(model):
    return SimpleNamespace(model=model, config=SimpleNamespace(http_options=None))


def test_stalled_gemini_4_relays_to_flash(monkeypatch):
    def behaviour(request, n):
        if n == 1:
            raise StreamTimeout('first_chunk')
        return 'ok'
    model, usage, seen = _model(monkeypatch, behaviour)
    assert asyncio.run(model._call(_request('gemini-4-carbon'))) == 'ok'
    assert seen[1][0] == 'gemini-3.5-flash'
    assert seen[0] == ('gemini-4-carbon', bg.RELAY_FIRST_CHUNK_MS)
    assert usage['relayModel'] == 'gemini-3.5-flash'


def test_flash_keeps_its_normal_first_chunk_limit(monkeypatch):
    model, usage, seen = _model(monkeypatch, lambda request, n: 'ok')
    assert asyncio.run(model._call(_request('gemini-3.5-flash'))) == 'ok'
    assert seen[0][1] >= bg.RELAY_FIRST_CHUNK_MS
    assert 'relayModel' not in usage


def test_total_timeout_is_not_relayed(monkeypatch):
    def behaviour(request, n):
        if n == 1:
            raise StreamTimeout('total')
        return 'ok'
    model, usage, seen = _model(monkeypatch, behaviour)
    asyncio.run(model._call(_request('gemini-4-carbon')))
    assert seen[1][0] == 'gemini-4-carbon'
    assert 'relayModel' not in usage


def test_only_gemini_4_relays():
    assert bg.needs_relay('gemini-4-neon') and not bg.needs_relay('gemini-3.5-flash')
