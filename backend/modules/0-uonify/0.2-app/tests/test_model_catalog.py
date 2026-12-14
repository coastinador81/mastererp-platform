"""Catálogo vivo de modelos: la base nunca se pierde y solo entra lo probado."""
from datetime import date

import pytest

from app import model_catalog as catalog
from app.creative_google_capabilities import ModelId


@pytest.fixture(autouse=True)
def _empty_state():
    catalog.STORE.override({})
    yield
    catalog.STORE.override({})


def _state(aliases, models):
    return {'schema': catalog.STATE_SCHEMA, 'aliases': aliases, 'models': models}


def test_without_live_state_every_alias_is_its_base():
    for name, alias in catalog.ALIASES.items():
        assert catalog.resolve_model(name) == alias.base
        assert catalog.live_id(alias.base) == alias.base


def test_bases_match_the_audited_catalog_and_uony_code():
    from app import uony_models, uony_live_gateway, uony_live_transcribe
    from app.creative_price_table import image_rates
    creative = {item.value for item in ModelId} - catalog.FIXED_MODELS
    bases = {alias.base for alias in catalog.ALIASES.values()}
    # Un sucesor de imagen que superó la prueba de humo puede entrar en el catálogo creativo con su
    # PROPIA fila de precio (Nano Banana 3 y 2 Lite, 11-12): no es base, pero cobra con lo suyo.
    own_price = set(image_rates()[2]) - bases
    assert own_price == {ModelId.NANO_BANANA_3.value, ModelId.NANO_BANANA_2_LITE.value}
    assert creative - own_price <= bases
    assert {uony_models.FLASH, uony_models.LITE, uony_models.PRO} <= bases
    assert set(uony_live_gateway.SUPPORTED_MODELS) <= bases
    assert uony_live_transcribe.MODEL in bases


@pytest.mark.parametrize('model,family', [
    ('gemini-3.8-flash', 'gemini-flash'), ('gemini-3.5-flash-lite', 'gemini-flash-lite'),
    ('gemini-3.1-pro-preview', 'gemini-pro'), ('gemini-3.8-live', 'gemini-live'),
    ('veo-3.2-fast-generate-001', 'veo-fast'), ('veo-3.1-generate-001', 'veo'),
    ('gemini-nano-banana-3', 'nano-banana'), ('gemini-3.1-flash-image', 'flash-image'),
    ('gemini-3-pro-image', 'pro-image'), ('gemini-3.8-flash-tts', 'gemini-tts'),
    ('gemini-omni-1.2-flash', 'omni-flash'), ('lyria-3-clip-preview', 'lyria-clip'),
    ('gemini-3.5-transcribe-live', 'gemini-transcribe-live'),
])
def test_families(model, family):
    assert catalog.family_of(model).name == family


def test_unknown_ids_have_no_family():
    for model in ('chirp-3-hd', 'imagen-4.0-generate-001', 'claude-x', '', None):
        assert catalog.family_of(model) is None


def test_versions_order_newest_last():
    flash = catalog.FAMILIES['gemini-flash']
    assert flash.version('gemini-3.5-flash') < flash.version('gemini-3.8-flash')
    assert flash.version('gemini-4-flash') > flash.version('gemini-3.8-flash')
    assert flash.version('gemini-4-flash-preview') < flash.version('gemini-4-flash')
    banana = catalog.FAMILIES['nano-banana']
    assert banana.version('gemini-nano-banana-2.1') < banana.version('gemini-nano-banana-3')


def test_live_model_used_only_after_its_smoke_test():
    catalog.STORE.override(_state({'chat.agente': 'gemini-3.8-flash'},
                                  {'gemini-3.8-flash': {'smoke': 'pending',
                                                        'launch_stage': 'ga'}}))
    assert catalog.resolve_model('chat.agente') == 'gemini-3.5-flash'
    catalog.STORE.override(_state({'chat.agente': 'gemini-3.8-flash'},
                                  {'gemini-3.8-flash': {'smoke': 'passed',
                                                        'launch_stage': 'ga'}}))
    assert catalog.resolve_model('chat.agente') == 'gemini-3.8-flash'
    assert catalog.live_id('gemini-3.5-flash') == 'gemini-3.8-flash'
    assert 'gemini-3.8-flash' in catalog.allowed_models('chat.agente')


def test_live_model_of_another_family_or_preview_is_refused():
    catalog.STORE.override(_state(
        {'chat.agente': 'gemini-3.8-flash-lite', 'imagen.rapida': 'gemini-nano-banana-3'},
        {'gemini-3.8-flash-lite': {'smoke': 'passed', 'launch_stage': 'ga'},
         'gemini-nano-banana-3': {'smoke': 'passed', 'launch_stage': 'preview'}}))
    assert catalog.resolve_model('chat.agente') == 'gemini-3.5-flash'
    assert catalog.resolve_model('imagen.rapida') == 'gemini-nano-banana-2.1'


def test_retiring_soon_or_missing_falls_back():
    alias = catalog.ALIASES['chat.agente']
    state = _state({}, {'gemini-3.8-flash': {'smoke': 'passed', 'launch_stage': 'ga',
                                             'retire_on': '2027-01-05'}})
    assert not catalog.usable('gemini-3.8-flash', alias, state, date(2026, 12, 10))
    assert catalog.usable('gemini-3.8-flash', alias, state, date(2026, 11, 1))
    state['models']['gemini-3.8-flash'].update(retire_on=None, missing_since='2026-12-01')
    assert not catalog.usable('gemini-3.8-flash', alias, state, date(2026, 11, 1))


def test_unavailable_report_blocks_at_once():
    alias = catalog.ALIASES['chat.agente']
    state = _state({}, {'gemini-3.8-flash': {'smoke': 'passed', 'launch_stage': 'ga'}})
    state['_unavailable'] = frozenset({'gemini-3.8-flash'})
    assert not catalog.usable('gemini-3.8-flash', alias, state)


def test_corrupt_state_is_ignored():
    assert catalog.parse_state('{') is None
    assert catalog.parse_state('{"schema": 99, "models": {}, "aliases": {}}') is None
    assert catalog.parse_state('[]') is None
    assert catalog.parse_state(None) is None


def test_canonical_model_maps_a_successor_to_its_base():
    assert catalog.canonical_model('veo-3.2-fast-generate-001') == ModelId.VEO_31_FAST.value
    assert catalog.canonical_model('gemini-nano-banana-3') == ModelId.NANO_BANANA_21.value
    assert catalog.canonical_model('chirp-3-hd') == 'chirp-3-hd'
    assert catalog.alias_for_model('gemini-3.8-flash-tts') == 'voz.narracion'
