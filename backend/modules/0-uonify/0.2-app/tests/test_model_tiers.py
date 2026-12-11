"""Calidades alta/media/baja: nombres de Google, precios, reparto y paso completo sin red."""
from datetime import date, datetime, timezone
from decimal import Decimal

from app import model_catalog as catalog
from app import model_naming as naming
from app import model_pricing as pricing
from app import model_tiers as tiers
from app import model_watch as watch
from tests.test_model_watch import FakeProber, FakeRedis, Response, _watch

TODAY = date(2026, 12, 10)


def test_new_google_ids_are_recognised_by_capability():
    assert naming.capability_of('gemini-4-carbon') == 'chat'
    assert naming.capability_of('gemini-4-neon') == 'chat'
    assert naming.capability_of('gemini-4-live') == 'vivo'
    assert naming.capability_of('gemini-nano-banana-3') == 'imagen'
    assert naming.capability_of('gemini-3.1-flash-lite-image') == 'imagen'
    assert naming.capability_of('veo-3.1-lite-generate-001') == 'video'
    assert naming.capability_of('gemini-omni-1.2-flash') == 'video_omni'
    assert naming.capability_of('gemini-3.8-flash-lite-tts') == 'voz_off'
    assert naming.capability_of('lyria-3-pro-preview') == 'musica'
    for other in ('gemini-4-live-translate', 'genie-4', 'gemini-4-neon-cyber',
                  'text-embedding-005', 'gemini-4-flash-image-x'):
        assert naming.capability_of(other) is None


def test_display_names_become_candidate_ids():
    assert naming.display_to_ids('Gemini 4 Carbon')[0] == 'gemini-4-carbon'
    assert 'gemini-3.1-flash-lite-image' in naming.display_to_ids(
        'Gemini 3.1 Flash-Lite Image (Nano Banana 2 Lite)')
    assert 'veo-3.1-lite-generate-001' in naming.display_to_ids('Veo 3.1 Lite')
    assert 'lyria-3-clip-preview' in naming.display_to_ids('Lyria 3')


PRICING_HTML = """
<table><tr><th>Model</th><th>Type</th><th>Price</th></tr>
<tr><td>Gemini 4 Neon</td><td>Input (text)</td><td>$3.00</td></tr>
<tr><td></td><td>Text output (response and reasoning)</td><td>$15.00</td></tr>
<tr><td>Gemini 4 Carbon* through November 30, 2026</td><td>Input</td><td>$2.00</td></tr>
<tr><td></td><td>Text output</td><td>$10.00</td></tr>
<tr><td>Gemini 4 Carbon (Starting December 1, 2026)</td><td>Input</td><td>$4.00</td></tr>
<tr><td></td><td>Text output</td><td>$20.00</td></tr>
<tr><td>Gemini 4 Hydrogen</td><td>Input</td><td>$1.50</td></tr>
<tr><td></td><td>Text output</td><td>$7.50</td></tr>
<tr><td>Gemini 3.5 Flash-Lite [2]</td><td>Input</td><td>$0.50</td></tr>
<tr><td></td><td>Text output</td><td>$2.50</td></tr>
<tr><td>Veo 3.1 Lite</td><td>Video + Audio generation</td><td>720p</td><td>$0.05 / 1 count</td></tr>
</table>
<table><tr><th>Model</th><th>Type</th><th>Price</th></tr>
<tr><td>Gemini 4 Neon</td><td>Text output</td><td>$27.00</td></tr></table>"""


def test_prices_take_the_row_in_effect_and_the_standard_table():
    prices = pricing.parse_prices(PRICING_HTML, TODAY)
    assert prices['gemini-4-neon'] == 15.0  # la primera tabla (estándar), no la de prioridad
    assert prices['gemini-4-carbon'] == 20.0  # la tarifa desde el 1 de diciembre
    assert prices['gemini-4-hydrogen'] == 7.5
    assert prices['gemini-3.5-flash-lite'] == 2.5
    assert prices['veo-3.1-lite-generate-001'] == 0.05
    assert pricing.parse_prices(PRICING_HTML, date(2026, 11, 1))['gemini-4-carbon'] == 10.0
    assert pricing.parse_prices('<html>cambió todo</html>', TODAY) == {}


def _state(models, prices):
    return {'schema': 1, 'aliases': {}, 'prices': prices,
            'models': {model: {'smoke': smoke, 'launch_stage': stage}
                       for model, (smoke, stage) in models.items()}}


CHAT = {'gemini-4-carbon': ('passed', 'ga'), 'gemini-4-neon': ('passed', 'ga'),
        'gemini-4-hydrogen': ('passed', 'ga'), 'gemini-3.8-flash': ('passed', 'ga'),
        'gemini-3.5-flash': ('base', 'ga'), 'gemini-3.5-flash-lite': ('base', 'ga'),
        'gemini-3.1-flash-lite': ('passed', 'ga'), 'gemini-3.1-pro-preview': ('base', 'preview'),
        'gemini-4-argon': ('failed', 'ga')}
CHAT_PRICES = {'gemini-4-carbon': 20, 'gemini-4-neon': 15, 'gemini-4-hydrogen': 7.5,
               'gemini-3.8-flash': 3.75, 'gemini-3.5-flash': 9, 'gemini-3.5-flash-lite': 2.5,
               'gemini-3.1-flash-lite': 1.5, 'gemini-3.1-pro-preview': 12,
               'gemini-4-argon': 25}


def test_tiers_follow_the_newest_generation_and_the_cheapest_for_low():
    result = tiers.compute(_state(CHAT, CHAT_PRICES), TODAY)['chat']
    # Argon no pasó la prueba; la preview no compite con modelos GA. Los Gemini 4 son la
    # generación más nueva (a igualdad, el más caro primero); baja = el más barato del resto.
    assert (result['alta'], result['media'], result['baja']) == (
        'gemini-4-carbon', 'gemini-4-neon', 'gemini-3.1-flash-lite')
    assert result['priced'] is True and 'gemini-3.1-pro-preview' not in result['order']


def test_owner_pin_wins_only_with_a_valid_candidate():
    state = _state(CHAT, CHAT_PRICES)
    pinned = tiers.compute(state, TODAY, {'chat': {'alta': 'gemini-4-neon'}})['chat']
    assert pinned['alta'] == 'gemini-4-neon'
    ignored = tiers.compute(state, TODAY, {'chat': {'alta': 'gemini-4-argon'}})['chat']
    assert ignored['alta'] == 'gemini-4-carbon'


def test_two_models_give_standard_equal_to_low_and_no_prices_keep_bases():
    video = _state({'veo-3.1-generate-001': ('base', 'ga'),
                    'veo-3.1-fast-generate-001': ('base', 'ga'),
                    'veo-3.1-lite-generate-001': ('passed', 'preview')},
                   {'veo-3.1-generate-001': 0.4, 'veo-3.1-fast-generate-001': 0.1,
                    'veo-3.1-lite-generate-001': 0.05})
    result = tiers.compute(video, TODAY)['video']
    assert (result['alta'], result['media'], result['baja']) == (
        'veo-3.1-generate-001', 'veo-3.1-fast-generate-001', 'veo-3.1-fast-generate-001')
    empty = tiers.compute(_state({}, {}), TODAY)['imagen']
    assert empty['priced'] is False and empty['alta'] == 'gemini-3-pro-image'


def test_resolve_quality_respects_what_the_caller_supports():
    state = _state(CHAT, CHAT_PRICES)
    state['tiers'] = tiers.compute(state, TODAY)
    catalog.STORE.override(state)
    try:
        assert catalog.resolve_quality('chat', 'alta') == 'gemini-4-carbon'
        assert catalog.resolve_quality('chat', 'media') == 'gemini-4-neon'
        # El chat de Uony usa las calidades: sus tres huecos de siempre se traducen solos.
        assert catalog.live_id('gemini-3.1-pro-preview') == 'gemini-4-carbon'
        assert catalog.live_id('gemini-3.5-flash') == 'gemini-4-neon'
        assert catalog.live_id('gemini-3.5-flash-lite') == 'gemini-3.1-flash-lite'
        # Un contrato que solo admite ciertos ids recibe el más cercano en precio.
        assert catalog.resolve_quality('chat', 'alta', {'gemini-4-neon',
                                                        'gemini-3.5-flash'}) == 'gemini-4-neon'
        assert catalog.resolve_quality('chat', 'media', {'gemini-3.5-flash'}) == 'gemini-3.5-flash'
        # Si un modelo elegido se cae (404), se deja de usar al momento.
        catalog.STORE.override({**state, '_unavailable': frozenset({'gemini-4-carbon'})})
        assert catalog.resolve_quality('chat', 'alta') == 'gemini-4-neon'
    finally:
        catalog.STORE.override({})
    assert catalog.resolve_quality('voz_off', 'baja', {'chirp-3-hd'}) == 'chirp-3-hd'
    assert catalog.resolve_quality('imagen', 'alta') == 'gemini-3-pro-image'


class PricedHttp:
    """Listado de Vertex + página de precios + confirmación por id (Veo no sale en el listado)."""

    def __init__(self):
        self.confirmed = []

    def get(self, url, params=None, timeout=None, headers=None):
        if url == watch.MODELS_URL:
            return Response(200, {'publisherModels': [
                {'name': f'publishers/google/models/{model}', 'launchStage': 'GA'}
                for model in ('gemini-3.5-flash', 'gemini-3.5-flash-lite', 'gemini-4-carbon',
                              'gemini-4-neon', 'gemini-4-hydrogen')]})
        if url == pricing.PRICING_URL:
            return Response(200, text=PRICING_HTML)
        if '/models/veo-3.1-lite-generate-001' in url:
            self.confirmed.append(url)
            if url.startswith('https://us-central1'):
                return Response(200, {'launchStage': 'PUBLIC_PREVIEW'})
            return Response(404, {})
        if '/v1beta1/publishers/google/models/' in url:
            return Response(404, {})
        return Response(200, text='')


def test_full_pass_tests_only_the_models_that_would_take_a_quality():
    redis, prober = FakeRedis(), FakeProber({'gemini-4-neon': False})
    item, store = _watch(redis, prober, datetime(2026, 12, 10, 21, tzinfo=timezone.utc))
    item.http = PricedHttp()
    config = watch.WatchConfig('00000000-0000-0000-0000-000000000000', Decimal('5'))
    item.run_once(config)
    state = store.state()
    # Veo 3.1 Lite no está en el listado: se confirma por id (solo en us-central1).
    assert state['models']['veo-3.1-lite-generate-001']['launch_stage'] == 'preview'
    assert 'gemini-4-carbon' in prober.calls and 'gemini-4-hydrogen' in prober.calls
    chat = state['tiers']['chat']
    assert (chat['alta'], chat['media'], chat['baja']) == (
        'gemini-4-carbon', 'gemini-4-hydrogen', 'gemini-3.5-flash-lite')
    assert state['prices']['gemini-4-carbon'] == 20.0


def test_watch_config_reads_owner_pins(tmp_path):
    (tmp_path / 'model-watch.json').write_text(
        '{"userId":"00000000-0000-0000-0000-000000000000",'
        '"qualityPins":{"chat":{"alta":"gemini-4-neon"}}}')
    assert watch.WatchConfig.load(str(tmp_path)).pins == {'chat': {'alta': 'gemini-4-neon'}}
    (tmp_path / 'model-watch.json').write_text(
        '{"userId":"00000000-0000-0000-0000-000000000000","qualityPins":{"chat":{"top":"x"}}}')
    try:
        watch.WatchConfig.load(str(tmp_path))
    except watch.WatchError:
        pass
    else:
        raise AssertionError('qualityPins inválido aceptado')


def test_images_follow_the_owner_order_nano_banana_3_then_2_1_then_2_lite():
    pool = {'gemini-nano-banana-3': 30, 'gemini-nano-banana-2.1': 30,
            'gemini-3.1-flash-lite-image': 30, 'gemini-3.1-flash-image': 60,
            'gemini-3-pro-image': 120}
    released = {'gemini-3.1-flash-lite-image': '2026-06-23', 'gemini-3.1-flash-image': '2026-05-28',
                'gemini-3-pro-image': '2026-05-28', 'gemini-nano-banana-3': '2026-12-10',
                'gemini-nano-banana-2.1': '2026-12-10'}  # sin fecha publicada: el día que se vio
    result = tiers.assign(pool, naming.QUALITY_BASES['imagen'], released)
    assert (result['alta'], result['media'], result['baja']) == (
        'gemini-nano-banana-3', 'gemini-nano-banana-2.1', 'gemini-3.1-flash-lite-image')
    # Sale un modelo nuevo: sube solo a alta y los demás bajan un escalón.
    newer = tiers.assign({**pool, 'gemini-nano-banana-4': 40}, naming.QUALITY_BASES['imagen'],
                         {**released, 'gemini-nano-banana-4': '2027-03-01'})
    assert (newer['alta'], newer['media']) == ('gemini-nano-banana-4', 'gemini-nano-banana-3')


def test_model_without_release_date_counts_as_just_released():
    result = tiers.assign({'gemini-4-argon': 20, 'gemini-4-carbon': 20, 'gemini-3.8-flash': 3},
                          naming.QUALITY_BASES['chat'], {'gemini-4-argon': '2026-10-13'})
    assert result['alta'] == 'gemini-4-carbon'


def test_display_names_never_show_raw_ids():
    assert naming.display_name('gemini-4-carbon') == 'Gemini 4 Carbon'
    assert naming.display_name('gemini-nano-banana-3') == 'Nano Banana 3'
    assert naming.display_name('gemini-3.1-flash-lite-image') == 'Nano Banana 2 Lite'
    assert naming.display_name('veo-3.1-fast-generate-001') == 'Veo 3.1 Fast'
    assert naming.display_name('gemini-3.1-flash-lite') == 'Gemini 3.1 Flash-Lite'
    assert naming.display_name('gemini-3.8-flash-tts') == 'Gemini 3.8 Flash TTS'
    assert naming.display_name('lyria-3-pro-preview') == 'Lyria 3 Pro (Preview)'


def test_advanced_options_and_per_request_chat_choice():
    state = _state(CHAT, CHAT_PRICES)
    state['tiers'] = tiers.compute(state, TODAY)
    catalog.STORE.override(state)
    try:
        options = catalog.catalog_options('chat')
        assert options[0] == {'id': 'gemini-4-carbon', 'name': 'Gemini 4 Carbon', 'price': 20,
                               'quality': 'alta'}
        assert 'gemini-4-argon' not in {option['id'] for option in options}  # sin prueba
        catalog.set_chat_choice('gemini-4-hydrogen')
        assert catalog.live_id('gemini-3.5-flash') == 'gemini-4-hydrogen'
        assert catalog.live_id('gemini-3.5-flash-lite') == 'gemini-3.1-flash-lite'  # internos
        catalog.set_chat_choice('gemini-4-argon')  # no está en el catálogo: se ignora
        assert catalog.live_id('gemini-3.5-flash') == 'gemini-4-neon'
    finally:
        catalog.set_chat_choice(None)
        catalog.STORE.override({})
    assert catalog.catalog_options('chat') == []


def test_uony_resolves_an_advanced_choice_through_the_medium_slot():
    from fastapi import HTTPException
    from app import uony_models
    catalog_view = {'models': [
        {'id': uony_models.FLASH, 'efforts': ['medium']},
        {'id': 'gemini-4-neon', 'label': 'Gemini 4 Neon', 'efforts': ['medium'],
         'group': 'advanced'}]}
    assert uony_models.resolve('gemini-4-neon', 'medium', catalog_view) == (
        uony_models.FLASH, 'Avanzado: Gemini 4 Neon')
    for model, effort in (('gemini-4-neon', 'high'), ('gemini-4-argon', 'medium')):
        try:
            uony_models.resolve(model, effort, catalog_view)
        except HTTPException as error:
            assert error.status_code == 409
        else:
            raise AssertionError('combinación no comprobada aceptada')


def test_written_agent_follows_the_chosen_quality_and_voice_stays_fast():
    from app.uony_conversation_worker import agent_model_for, VOICE_AGENT_MODEL
    from app import uony_models
    assert agent_model_for(False, uony_models.PRO) == uony_models.PRO
    assert agent_model_for(False, uony_models.LITE) == uony_models.LITE
    assert agent_model_for(False, 'algo-raro') == uony_models.FLASH
    assert agent_model_for(True, uony_models.PRO) == VOICE_AGENT_MODEL
