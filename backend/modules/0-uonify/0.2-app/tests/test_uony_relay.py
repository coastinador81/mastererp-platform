"""Relevo (11-12-2026): si Gemini 4 no empieza a responder en 20 s en la primera
llamada del turno, o falla de forma pasajera en cualquier llamada (504, 503, 429),
la misma llamada y el resto del turno van a Gemini 3.5 Flash."""
import asyncio
from types import SimpleNamespace

from app import uony_bounded_gemini as bg
from app.uony_call_policy import CallPolicy, StreamTimeout
from google.genai import errors, types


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


def _request(model, contents=None):
    return SimpleNamespace(model=model, config=SimpleNamespace(http_options=None),
                           contents=contents)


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


def test_flash_first_attempt_has_the_quick_first_chunk_limit(monkeypatch):
    model, usage, seen = _model(monkeypatch, lambda request, n: 'ok')
    assert asyncio.run(model._call(_request('gemini-3.5-flash'))) == 'ok'
    assert seen[0][1] == bg.QUICK_FIRST_CHUNK_MS
    assert 'relayModel' not in usage


def test_stalled_flash_is_retried_at_once_with_the_normal_limit(monkeypatch):
    def behaviour(request, n):
        if n == 1:
            raise StreamTimeout('first_chunk')
        return 'ok'
    model, usage, seen = _model(monkeypatch, behaviour)
    waits = []
    real_sleep = asyncio.sleep
    async def sleep(seconds):
        waits.append(seconds)
        await real_sleep(0)
    monkeypatch.setattr(bg.asyncio, 'sleep', sleep)
    assert asyncio.run(model._call(_request('gemini-3.5-flash'))) == 'ok'
    assert [m for m, _ in seen] == ['gemini-3.5-flash', 'gemini-3.5-flash']
    assert seen[0][1] == bg.QUICK_FIRST_CHUNK_MS
    assert seen[1][1] > bg.QUICK_FIRST_CHUNK_MS
    assert waits == [0]
    assert 'relayModel' not in usage


def test_a_model_outside_the_quick_list_keeps_the_normal_limit(monkeypatch):
    model, usage, seen = _model(monkeypatch, lambda request, n: 'ok')
    assert asyncio.run(model._call(_request('gemini-3.1-pro-preview'))) == 'ok'
    assert seen[0][1] >= bg.RELAY_FIRST_CHUNK_MS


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


def _signed_history():
    call = types.Part(function_call=types.FunctionCall(name='set_ai_model', args={}),
                      thought_signature=b'carbon-signature')
    return [types.Content(role='model', parts=[call])]


def test_gemini_4_server_error_after_a_tool_relays_with_skip_signature(monkeypatch):
    def behaviour(request, n):
        if n == 1:
            raise errors.ServerError(504, {'error': {'code': 504, 'status': 'DEADLINE_EXCEEDED'}})
        return 'ok'
    model, usage, seen = _model(monkeypatch, behaviour)
    usage['calls'] = 1  # The call after set_ai_model.
    request = _request('gemini-4-carbon', _signed_history())
    assert asyncio.run(model._call(request)) == 'ok'
    assert [m for m, _ in seen] == ['gemini-4-carbon', 'gemini-3.5-flash']
    assert request.contents[0].parts[0].thought_signature == bg.SKIP_SIGNATURE
    assert usage['relayModel'] == 'gemini-3.5-flash'


def test_flash_server_error_relays_to_the_other_flash(monkeypatch):
    """15-12 (ai-dev): 3.8 Flash dio 504 tras las herramientas y el turno se perdió. Pasa al otro Flash al momento."""
    def behaviour(request, n):
        if n == 1:
            raise errors.ServerError(504, {'error': {'code': 504, 'status': 'DEADLINE_EXCEEDED'}})
        return 'ok'
    model, usage, seen = _model(monkeypatch, behaviour)
    waits = []
    real_sleep = asyncio.sleep
    async def sleep(seconds):
        waits.append(seconds)
        await real_sleep(0)
    monkeypatch.setattr(bg.asyncio, 'sleep', sleep)
    usage['calls'] = 2
    request = _request('gemini-3.8-flash', _signed_history())
    assert asyncio.run(model._call(request)) == 'ok'
    assert [m for m, _ in seen] == ['gemini-3.8-flash', 'gemini-3.5-flash']
    assert waits == [0]
    assert request.contents[0].parts[0].thought_signature == bg.SKIP_SIGNATURE
    assert usage['relayModel'] == 'gemini-3.5-flash'


def test_flash_3_5_relays_to_3_8_and_lite_never_relays():
    assert bg.FLASH_RELAY['gemini-3.5-flash'] == 'gemini-3.8-flash'
    assert 'gemini-3.5-flash-lite' not in bg.FLASH_RELAY
    from app.uony_call_policy import ALLOWED_AGENT_MODELS
    assert set(bg.FLASH_RELAY) | set(bg.FLASH_RELAY.values()) <= ALLOWED_AGENT_MODELS
