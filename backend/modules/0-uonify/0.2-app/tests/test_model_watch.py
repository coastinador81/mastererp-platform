"""Vigilante de modelos: descubre, prueba con tope de gasto y cambia solo, sin red real."""
from datetime import date, datetime, timezone
from decimal import Decimal

import pytest

from app import model_catalog as catalog
from app import model_watch as watch


class FakeRedis:
    def __init__(self):
        self.data, self.hashes = {}, {}

    def get(self, key):
        return self.data.get(key)

    def set(self, key, value, nx=False, ex=None):
        if nx and key in self.data:
            return False
        self.data[key] = value
        return True

    def delete(self, key):
        self.data.pop(key, None)

    def incrbyfloat(self, key, amount):
        self.data[key] = str(float(self.data.get(key, '0')) + amount)

    def expire(self, key, seconds):
        return True

    def hkeys(self, key):
        return list(self.hashes.get(key, {}))

    def hset(self, key, field, value):
        self.hashes.setdefault(key, {})[field] = value


class FakeStore(catalog._Store):
    def __init__(self, client):
        super().__init__()
        self._client, self._client_ready = client, True


class FakeProber:
    def __init__(self, results):
        self.results, self.calls = results, []

    can_probe = staticmethod(watch.Prober.can_probe)
    cost = staticmethod(watch.Prober.cost)

    def probe(self, alias, model, token, project):
        self.calls.append(model)
        return self.results.get(model, True)


class Response:
    def __init__(self, status, data=None, text=''):
        self.status_code, self._data, self.text = status, data, text

    def json(self):
        return self._data


LIFECYCLE_HTML = """
<table><tr><th>Model ID</th><th>Release date</th><th>Retirement date</th>
<th>Recommended upgrade</th></tr>
<tr><td><code>gemini-3.5-flash</code></td><td>May 19, 2026</td><td>December 20, 2026</td>
<td><code>gemini-3.8-flash</code></td></tr>
<tr><td><code>veo-3.1-fast-generate-001</code></td><td>x</td><td>May 4, 2027 or later</td>
<td><code>gemini-omni-1.2-flash</code></td></tr>
</table>"""


class FakeHttp:
    def __init__(self, models):
        self.models = models

    def get(self, url, params=None, timeout=None, headers=None):
        if url == watch.MODELS_URL:
            return Response(200, {'publisherModels': [
                {'name': f'publishers/google/models/{model}', 'launchStage': stage}
                for model, stage in self.models.items()]})
        return Response(200, text=LIFECYCLE_HTML)


DISCOVERED = {'gemini-3.5-flash': 'GA', 'gemini-3.8-flash': 'GA', 'gemini-3.5-flash-lite': 'GA',
              'gemini-nano-banana-2.1': 'GA', 'gemini-nano-banana-3': 'GA',
              'gemini-4-flash': 'PUBLIC_PREVIEW', 'veo-3.1-fast-generate-001': 'GA',
              'veo-3.2-fast-generate-001': 'GA', 'gemini-2.5-flash': 'GA',
              'text-embedding-005': 'GA'}


def _watch(redis, prober, now, models=DISCOVERED):
    store = FakeStore(redis)
    item = watch.ModelWatch.__new__(watch.ModelWatch)
    item.store, item.prober, item.http = store, prober, FakeHttp(models)
    item.clock = lambda: now
    item.credential = lambda config: ('token', 'proyecto-prueba')
    return item, store


NOW = datetime(2026, 12, 10, 21, 0, tzinfo=timezone.utc)
CONFIG = watch.WatchConfig('00000000-0000-0000-0000-000000000000', Decimal('5'))


def test_parse_lifecycle_reads_retirement_and_replacement():
    life = watch.parse_lifecycle(LIFECYCLE_HTML)
    assert life['gemini-3.5-flash'] == {'retire_on': '2026-12-20', 'replacement': 'gemini-3.8-flash',
                                        'released': '2026-05-19'}
    assert life['veo-3.1-fast-generate-001']['retire_on'] == '2027-05-04'


def test_parse_discovery_keeps_known_families_and_prefers_ga():
    found = watch.parse_discovery([{'publisherModels': [
        {'name': 'publishers/google/models/gemini-3.8-flash@001', 'launchStage': 'PUBLIC_PREVIEW'},
        {'name': 'publishers/google/models/gemini-3.8-flash@002', 'launchStage': 'GA'},
        {'name': 'publishers/google/models/text-embedding-005', 'launchStage': 'GA'}]}])
    assert found == {'gemini-3.8-flash': 'ga'}


def test_full_pass_probes_new_models_and_switches_chat_but_not_studio():
    redis, prober = FakeRedis(), FakeProber({})
    item, store = _watch(redis, prober, NOW)
    report = item.run_once(CONFIG)
    state = store.state()
    # Nuevos de familias con función, en GA y más nuevos que la base: probados.
    assert set(prober.calls) == {'gemini-3.8-flash', 'gemini-nano-banana-3',
                                 'veo-3.2-fast-generate-001'}
    assert state['models']['gemini-4-flash']['smoke'] == 'pending'  # preview: espera a GA
    # Más viejo que la base: no se prueba salvo que una calidad lo pida (sin precios, no).
    assert state['models']['gemini-2.5-flash']['smoke'] == 'pending'
    assert 'text-embedding-005' not in state['models']
    # El chat pasa solo al más nuevo probado; además la base se retira en 10 días.
    assert state['aliases']['chat.agente'] == 'gemini-3.8-flash'
    catalog.STORE.override(state)
    try:
        assert catalog.live_id('gemini-3.5-flash') == 'gemini-3.8-flash'
    finally:
        catalog.STORE.override({})
    # El Estudio no cambia mientras su base siga viva: el sucesor queda probado y listo.
    assert state['aliases']['video.rapido'] == 'veo-3.1-fast-generate-001'
    assert state['models']['veo-3.2-fast-generate-001']['smoke'] == 'passed'
    assert {c['alias'] for c in report.changes} == {'chat.agente'}
    assert Decimal(redis.get(item._spend_key(NOW))) == Decimal('1.72')


def test_budget_cap_skips_probes_that_do_not_fit():
    redis, prober = FakeRedis(), FakeProber({})
    redis.data[watch.SPEND_KEY + '2026-12'] = '4.9'
    item, store = _watch(redis, prober, NOW)
    report = item.run_once(CONFIG)
    assert prober.calls == ['gemini-3.8-flash']  # 0,02 cabe; vídeo e imagen no
    assert set(report.skipped_budget) == {'gemini-nano-banana-3', 'veo-3.2-fast-generate-001'}
    assert store.state()['models']['veo-3.2-fast-generate-001']['smoke'] == 'pending'


def test_failed_probe_is_retried_once_and_never_used():
    redis, prober = FakeRedis(), FakeProber({'gemini-3.8-flash': False})
    item, store = _watch(redis, prober, NOW)
    item.run_once(CONFIG)
    assert store.state()['models']['gemini-3.8-flash']['smoke'] == 'retry'
    item.run_once(CONFIG)
    state = store.state()
    assert state['models']['gemini-3.8-flash']['smoke'] == 'failed'
    assert state['aliases']['chat.agente'] == 'gemini-3.5-flash'


def test_studio_switches_to_tested_successor_when_its_model_retires():
    redis, prober = FakeRedis(), FakeProber({})
    item, store = _watch(redis, prober, NOW)
    item.run_once(CONFIG)
    later = datetime(2027, 4, 10, tzinfo=timezone.utc)  # a menos de 30 días del 4-05-2027
    item.clock = lambda: later
    report = item.run_once(CONFIG)
    assert store.state()['aliases']['video.rapido'] == 'veo-3.2-fast-generate-001'
    assert {'alias': 'video.rapido', 'reason': 'retirada'}.items() <= next(
        c for c in report.changes if c['alias'] == 'video.rapido').items()


def test_model_that_disappears_is_dropped_but_partial_listing_is_not_trusted():
    redis, prober = FakeRedis(), FakeProber({})
    item, store = _watch(redis, prober, NOW)
    item.run_once(CONFIG)
    # Listado parcial (casi vacío): nada se marca como desaparecido.
    item.http = FakeHttp({'gemini-3.5-flash': 'GA'})
    item.run_once(CONFIG)
    assert not store.state()['models']['gemini-3.8-flash'].get('missing_since')
    # Listado completo sin 3.8: se marca y el chat vuelve a la base.
    models = dict(DISCOVERED)
    models.pop('gemini-3.8-flash')
    item.http = FakeHttp(models)
    item.run_once(CONFIG)
    state = store.state()
    assert state['models']['gemini-3.8-flash']['missing_since']
    assert state['aliases']['chat.agente'] == 'gemini-3.5-flash'


def test_discovery_error_stops_the_pass_without_touching_state():
    class Denied(FakeHttp):
        def get(self, url, **kwargs):
            return Response(403, {})
    redis = FakeRedis()
    item, store = _watch(redis, FakeProber({}), NOW)
    item.http = Denied({})
    with pytest.raises(watch.WatchError):
        item.run_once(CONFIG)
    assert redis.get(catalog.STATE_KEY) is None


def test_config_requires_a_user_and_a_sane_budget(tmp_path):
    assert watch.WatchConfig.load(str(tmp_path)) is None
    (tmp_path / watch.CONFIG_FILE).write_text('{"userId": "x"}')
    with pytest.raises(watch.WatchError):
        watch.WatchConfig.load(str(tmp_path))
    (tmp_path / watch.CONFIG_FILE).write_text(
        '{"userId": "00000000-0000-0000-0000-000000000000", "monthlyBudgetUsd": 5}')
    assert watch.WatchConfig.load(str(tmp_path)).budget_usd == Decimal('5')


def test_choose_never_leaves_a_function_without_model():
    alias = catalog.ALIASES['musica.clip']
    state = {'models': {alias.base: {'retire_on': '2026-12-15'}}, 'aliases': {}}
    assert watch.choose(alias, state, date(2026, 12, 10)) == (alias.base, 'sin_alternativa')


class RecordingHttp:
    def __init__(self, responses):
        self.responses, self.posts = list(responses), []

    def post(self, url, json=None, timeout=None, headers=None):
        self.posts.append((url, json))
        return self.responses.pop(0)


def test_image_probe_uses_the_production_request_with_the_new_model():
    http = RecordingHttp([Response(200, {'candidates': [{'content': {'parts': [
        {'inlineData': {'mimeType': 'image/png', 'data': 'iVBORw0KGgo='}}]}}]})])
    alias = catalog.ALIASES['imagen.rapida']
    assert watch.Prober(http).probe(alias, 'gemini-nano-banana-3', 't', 'proyecto-prueba')
    url, body = http.posts[0]
    assert '/models/gemini-nano-banana-3:generateContent' in url
    assert body['generationConfig']['responseModalities'] == ['TEXT', 'IMAGE']


def test_speech_probe_requires_audio():
    http = RecordingHttp([Response(200, {'candidates': [{'content': {'parts': [{'text': 'x'}]}}]})])
    alias = catalog.ALIASES['voz.narracion']
    assert not watch.Prober(http).probe(alias, 'gemini-3.8-flash-tts', 't', 'proyecto-prueba')
    assert '/models/gemini-3.8-flash-tts:generateContent' in http.posts[0][0]


def test_video_probe_polls_the_operation_of_the_new_model():
    op = 'projects/proyecto-prueba/locations/us-central1/publishers/google/models/veo-3.2-fast-generate-001/operations/abc'
    http = RecordingHttp([Response(200, {'name': op}), Response(200, {'done': False}),
                          Response(200, {'done': True, 'response': {'videos': [
                              {'mimeType': 'video/mp4', 'bytesBase64Encoded': 'AAAA'}]}})])
    alias = catalog.ALIASES['video.rapido']
    assert watch.Prober(http, sleep=lambda s: None).probe(
        alias, 'veo-3.2-fast-generate-001', 't', 'proyecto-prueba')
    assert http.posts[0][0].endswith('/models/veo-3.2-fast-generate-001:predictLongRunning')
    assert http.posts[0][1]['parameters']['durationSeconds'] == 4
    assert http.posts[1] == (http.posts[0][0].replace(':predictLongRunning', ':fetchPredictOperation'),
                             {'operationName': op})


def test_families_without_a_safe_probe_are_not_probed():
    for name in ('musica.clip', 'video.omni', 'voz.transcripcion'):
        assert not watch.Prober.can_probe(catalog.ALIASES[name])


def test_scheduled_pass_is_idle_without_config_and_never_overlaps(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from app import run_model_watch as runner
    settings = SimpleNamespace(secrets_directory=str(tmp_path))
    assert runner.run_once(settings, None) is False  # sin model-watch.json
    (tmp_path / watch.CONFIG_FILE).write_text(
        '{"userId": "00000000-0000-0000-0000-000000000000"}')
    redis = FakeRedis()
    monkeypatch.setattr(catalog, 'STORE', FakeStore(redis))
    redis.data[watch.LOCK_KEY] = '1'
    assert runner.run_once(settings, None) is False  # otra pasada en curso
    del redis.data[watch.LOCK_KEY]
    calls = []

    class Done:
        def __init__(self, *args):
            pass

        def run_once(self, config):
            calls.append(config.user_id)
            return watch.RunReport()
    monkeypatch.setattr(runner, 'ModelWatch', Done)
    assert runner.run_once(settings, None) is True
    assert calls and watch.LOCK_KEY not in redis.data
