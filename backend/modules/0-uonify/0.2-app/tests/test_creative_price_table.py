"""Tabla de precios en código (S4): integridad, huella, cambio a euros y validadores por versión de la tabla.

Red interna: la prueba de verdad es la del dueño por la interfaz real (la tarjeta con «Como máximo ≈ 0,82 €»).
Mientras tests/ no sea puerta de la CI (F1.10), cada PR que toque la tabla lleva este fichero en verde.
"""

from dataclasses import fields, replace
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from hashlib import sha256
from importlib.util import find_spec
import json
from pathlib import Path
import re
import sys
from types import ModuleType

import pytest

from app import creative_price_table
from app.creative_batch_pricing import batch_pricing_readiness
from app.creative_clips_only_binding import clip_limits, clips_only_execution_binding
from app.creative_clips_only_direction import compile_clips_only_animation_batch
from app.creative_clips_only_draft import clips_only_video_draft
from app.creative_clips_only_pricing import (clips_only_clip_usage_ceiling, clips_only_cost_ceilings,
                                             clips_only_table_rates)
from app.creative_clips_only_quote_route import _max_eur
from app.creative_composite_quote import (ExecutionBinding, RequestOperationBinding,
                                          canonical_json, canonical_sha256,
                                          composite_quote_readiness)
from app.creative_execution_operations import video_request_operations
from app.creative_google_generation_costs import (GoogleMaximumUnavailable,
                                                  google_generation_cost_ceiling,
                                                  table_generation_rates)
from app.creative_music_contracts import music_request
from app.creative_planning import AUDITED_PROJECT
from app.creative_price_table import (CRAFT_CLIP, EUR_PER_USD, GCS_CLASS_A, GCS_CLASS_B,
                                      GCS_STORAGE, GCS_TRANSFER, PRICES, QUOTE_TTL,
                                      STORAGE_PRICING_URL, TRANSCODER_HD, VEO_FAST, VEO_STANDARD,
                                      CHIRP_HD, IMAGE_INPUT, IMAGE_OUTPUT_1K, IMAGE_TEXT_OUTPUT, LYRIA_CLIP,
                                      TablePrice, _current_or_stop, _payload, build_price_table,
                                      current_price_table, price_table_sha256,
                                      quote_priced_with_current_table, quote_window_ok,
                                      table_is_current, usd_to_eur)
from app.creative_request_fingerprint import request_snapshot_json
from app.creative_veo_first_frame import VeoFrameGcsReference
from app.creative_video_contracts import veo_request
from app.settings import Settings


NOW = datetime(2026, 11, 29, 12, tzinfo=timezone.utc)
PROJECT = 'uonify-757ec8c3ab3245ffa45d'


def _table(**changes):
    table = current_price_table()
    values = {'prices': table.prices, 'craft': table.craft, 'exchange': table.exchange,
              'quote_ttl': table.quote_ttl, **changes}
    return build_price_table(values['prices'], values['craft'], values['exchange'], values['quote_ttl'])


def _with_price(key, usd):
    return tuple(TablePrice(item.key, Decimal(usd), item.unit, item.source, item.observed_at,
                            item.evidence, item.evidence_sha256) if item.key == key else item
                 for item in PRICES)


def test_every_price_carries_its_source_date_evidence_and_unit():
    table = current_price_table()
    assert table.valid is True and table.sha256 == price_table_sha256()
    # Lo que pide la cotización del vídeo de 8 s, Veo 3.1 (ya en creative_pricing) y, desde el 10-12, la imagen
    # de Nano Banana 2.1, el clip de Lyria 3 y la voz Chirp 3 HD del Estudio: nada sin evidencia.
    # Desde el 11-12 también Nano Banana 3 (calidad alta) y Nano Banana 2 Lite (calidad baja).
    lyria = 'lyria-3-clip-preview'
    images = ('gemini-nano-banana-2.1', 'gemini-nano-banana-3', 'gemini-3.1-flash-lite-image')
    assert {item.key for item in table.prices} == {
        VEO_FAST, VEO_STANDARD, GCS_STORAGE, GCS_CLASS_A, GCS_CLASS_B, GCS_TRANSFER, TRANSCODER_HD,
        LYRIA_CLIP + lyria, CHIRP_HD,
        *(prefix + model for model in images for prefix in (IMAGE_INPUT, IMAGE_TEXT_OUTPUT, IMAGE_OUTPUT_1K))}
    for item in table.prices:
        assert isinstance(item.usd, Decimal) and item.usd > 0
        assert item.unit.startswith('USD por ')
        assert item.source.startswith('https://cloud.google.com/')
        assert date.fromisoformat(item.observed_at) <= date(2026, 12, 10)
        assert len(item.evidence) > 40 and len(item.evidence_sha256) == 64
    assert table.price(VEO_FAST).usd == Decimal('0.10')
    assert 'por segundo' in table.price(VEO_FAST).unit
    # Una sola captura por página de precios.
    pages = {}
    for item in table.prices:
        pages.setdefault(item.source, set()).add(item.evidence_sha256)
    assert all(len(values) == 1 for values in pages.values())
    assert len(CRAFT_CLIP.evidence_sha256) == 64 and '0,00' in CRAFT_CLIP.statement


def test_the_exchange_to_euros_is_explicit_and_rounds_up_to_the_cent():
    assert EUR_PER_USD.eur_per_usd == Decimal('1.00')
    assert EUR_PER_USD.source and EUR_PER_USD.evidence and date.fromisoformat(EUR_PER_USD.observed_at)
    assert usd_to_eur('0.82') == Decimal('0.82')
    assert usd_to_eur('0.811') == Decimal('0.82')
    with pytest.raises(ValueError):
        usd_to_eur('-0.01')
    with pytest.raises(ValueError):
        usd_to_eur('no-es-un-importe')


def test_the_fingerprint_is_the_canonical_hash_of_the_whole_table():
    table = current_price_table()
    canonical = json.dumps(_payload(table.prices, table.craft, table.exchange, table.quote_ttl),
                           ensure_ascii=False, sort_keys=True, separators=(',', ':'))
    assert table.sha256 == sha256(canonical.encode()).hexdigest()
    assert _table().sha256 == table.sha256
    changed = {
        'cifra': _table(prices=_with_price(VEO_FAST, '0.12')),
        'cambio': _table(exchange=replace(EUR_PER_USD, eur_per_usd=Decimal('1.05'))),
        'evidencia': _table(prices=tuple(replace(item, evidence=item.evidence + ' Revisada.')
                                         if item.key == GCS_STORAGE else item for item in PRICES)),
        'vigencia': _table(quote_ttl=timedelta(hours=1)),
    }
    assert all(item.valid for item in changed.values())
    assert len({table.sha256, *(item.sha256 for item in changed.values())}) == 5


# La huella de la tabla, fijada (consultor-google, 29-11): cambiar una cifra, una fuente, una evidencia, el cambio a
# euros o la vigencia obliga a cambiar esta línea en el mismo PR, con el veto del Consultor y la revisión de REA.
PRICE_TABLE_SHA256 = '428f0a781ab087325aa862795e76795050b790a16634286177c308785c40b812'


def test_the_price_table_fingerprint_is_pinned():
    assert price_table_sha256() == PRICE_TABLE_SHA256


def _changed(key, **changes):
    return tuple(replace(item, **changes) if item.key == key else item for item in PRICES)


# Las tres erratas del hallazgo M1: una fecha mal escrita, una huella de 63 caracteres y una segunda captura
# para la página de Storage (que ya tiene la suya en las demás filas).
_BAD_DATE = _changed(VEO_FAST, observed_at='2026-1-28')
_SHORT_HASH = _changed(TRANSCODER_HD,
                       evidence_sha256=current_price_table().price(TRANSCODER_HD).evidence_sha256[:63])
_TWO_CAPTURES = _changed(GCS_CLASS_A, evidence_sha256='0' * 64)


@pytest.mark.parametrize('changes', [
    {'prices': ()},
    {'prices': _with_price(VEO_FAST, '0')},
    {'prices': (*PRICES, PRICES[0])},
    {'prices': _changed(VEO_FAST, source='https://example.test/precios')},
    {'prices': _changed(GCS_STORAGE, observed_at='28-10-2026')},
    {'prices': _BAD_DATE},
    {'prices': _SHORT_HASH},
    {'prices': _TWO_CAPTURES},
    {'exchange': replace(EUR_PER_USD, eur_per_usd=Decimal('0'))},
    {'quote_ttl': timedelta(days=2)},
])
def test_a_table_without_evidence_or_with_bad_figures_is_not_valid(changes):
    table = _table(**changes)
    assert table.valid is False and table.sha256 == ''


@pytest.mark.parametrize('prices, says', [
    (_BAD_DATE, VEO_FAST), (_SHORT_HASH, TRANSCODER_HD), (_TWO_CAPTURES, STORAGE_PRICING_URL)])
def test_a_current_table_that_does_not_validate_stops_the_import_and_says_what_fails(prices, says):
    # Hallazgo M1: tests/ aún no corre en la CI (F1.10), que solo importa app.main y los workers
    # (ci/pruebas_imagen.sh). Antes, la tabla no válida dejaba todo «sin precio» sin ningún error ni log.
    with pytest.raises(RuntimeError, match='no es válida') as caught:
        _current_or_stop(prices, CRAFT_CLIP, EUR_PER_USD, QUOTE_TTL)
    assert says in str(caught.value)
    assert _current_or_stop(PRICES, CRAFT_CLIP, EUR_PER_USD, QUOTE_TTL).sha256 == price_table_sha256()


def test_the_module_with_a_badly_written_date_does_not_import(monkeypatch):
    # El propio fichero con su primera fecha mal escrita: el import falla, que es lo que para la CI.
    source = Path(creative_price_table.__file__).read_text(encoding='utf-8')
    broken = re.sub(r"'\d{4}-\d{2}-\d{2}'", "'2026-1-28'", source, count=1)
    assert broken != source
    module = ModuleType('app._tabla_de_precios_mal_escrita')
    module.__package__ = 'app'
    monkeypatch.setitem(sys.modules, module.__name__, module)
    with pytest.raises(RuntimeError, match='no es válida'):
        exec(compile(broken, creative_price_table.__file__, 'exec'), module.__dict__)


def test_the_operator_file_path_is_gone():
    # Una sola fuente de precio: ni el campo de configuración ni el puerto del fichero de operador.
    assert 'creative_clips_only_rate_snapshots' not in {item.name for item in fields(Settings)}
    assert find_spec('app.creative_clips_only_rate_snapshots') is None


def _binding_for(request):
    snapshot = json.loads(request_snapshot_json(request))
    operation = RequestOperationBinding(
        '22222222-2222-4222-8222-222222222222', 1, 'clip-01', 'video_generation',
        canonical_sha256(snapshot), request.model, request.endpoint, canonical_json(snapshot))
    return ExecutionBinding('11111111-1111-4111-8111-111111111111', 1, 'a' * 64, 'b' * 64, 'c' * 64,
                            canonical_sha256([]), 'd' * 64, (operation,), 'clips-only', '090',
                            'veo_clip', 'e' * 64)


def _veo_ceiling(rates, now=NOW):
    request = veo_request(PROJECT, 'veo-3.1-fast-generate-001', 'A red fox in the snow', duration_seconds=8)
    return google_generation_cost_ceiling(
        _binding_for(request), '22222222-2222-4222-8222-222222222222', request, rates, now=now)


def test_the_8_second_veo_31_fast_line_comes_from_the_table():
    line = _veo_ceiling(table_generation_rates(now=NOW))
    assert line.service == 'google_veo' and line.max_usd == Decimal('0.80')
    assert line.price_table_sha256 == price_table_sha256()
    assert (line.checked_at, line.expires_at) == (NOW, NOW + QUOTE_TTL)


def test_the_8_second_photo_quote_is_priced_from_the_table():
    # Hallazgo M2: la ruta de la foto, la única cobrada de verdad (31-10), cotiza con clips_only_table_rates.
    # Es la cadena de clips_only_build_quote_inputs sin sus tres lecturas de la base (la foto, el ancla del plan y
    # el manifiesto), que aquí van hechas. Si un techo fallara con la foto, la orquestación lo convertiría en
    # «sin precio» sin ningún error, y ninguna prueba de texto lo vería.
    frame = VeoFrameGcsReference('gs://uonify-clips-prueba/creative/users/u/inputs/foto.png', 'image/png',
                                 123456, 'f' * 64, 1700000000000000)
    directed = compile_clips_only_animation_batch(frame, project=AUDITED_PROJECT, aspect_ratio='16:9',
                                                  guidance='El producto gira despacio')
    (request,) = directed.batch.requests             # veo_first_frame_request de Veo 3.1 Fast, 8 s
    assert request.mode == 'reference_to_video' and request.body['parameters']['durationSeconds'] == 8
    assert request.body['instances'][0]['image']['gcsUri'] == frame.uri
    pricing = batch_pricing_readiness(directed.batch)
    assert pricing.known_generation_component_usd == Decimal('0.80')
    draft = clips_only_video_draft(directed, pricing)
    binding = clips_only_execution_binding(
        draft, video_request_operations(draft, directed), plan_id='11111111-1111-4111-8111-111111111111',
        plan_revision=1, source_plan_sha256='b' * 64,
        input_manifest_sha256=canonical_sha256([{'sha256': frame.sha256}]), limits=clip_limits(8, '720p'))
    generation, infrastructure = clips_only_table_rates(now=NOW)
    ceilings = clips_only_cost_ceilings(binding, request, clips_only_clip_usage_ceiling(),
                                        generation_rates=generation, infrastructure_rates=infrastructure,
                                        now=NOW)
    readiness = composite_quote_readiness(binding, ceilings, now=NOW)
    quote = json.loads(readiness.quote_snapshot_json)
    assert readiness.complete is True and readiness.max_total_usd == '0.82'
    assert _max_eur(readiness.max_total_usd) == '0.82'   # lo que ve la tarjeta, en €
    assert len(quote['costs']) == 5 and {item['service']: item['maxUsd'] for item in quote['costs']} == {
        'google_veo': '0.80', 'google_cloud_storage': '0.01', 'google_transcoder': '0.00',
        'craft_render': '0.00', 'google_cloud_transfer': '0.01'}
    assert {item['priceTableSha256'] for item in quote['costs']} == {price_table_sha256()}
    assert {item['expiresAt'] for item in quote['costs']} == {(NOW + QUOTE_TTL).isoformat()}
    assert quote['expiresAt'] == readiness.expires_at == (NOW + QUOTE_TTL).isoformat()


@pytest.mark.parametrize('change', [
    {'veo_audio_720p_per_second_usd': {'veo-3.1-fast-generate-001': Decimal('0.05'),
                                       'veo-3.1-generate-001': Decimal('0.40')}},
    {'image_1k_output_usd': {'gemini-3-pro-image': Decimal('0.134')}},
    {'price_table_sha256': 'f' * 64},
    {'pricing_evidence_sha256': 'f' * 64},
])
def test_generation_rates_that_are_not_the_current_table_are_rejected(change):
    with pytest.raises(ValueError, match='no está vigente'):
        _veo_ceiling(replace(table_generation_rates(now=NOW), **change))


def test_rates_quoted_with_another_table_version_are_rejected_after_a_deploy(monkeypatch):
    before = table_generation_rates(now=NOW)
    monkeypatch.setattr(creative_price_table, '_CURRENT', _table(prices=_with_price(VEO_FAST, '0.12')))
    assert not table_is_current(before.price_table_sha256)
    with pytest.raises(ValueError, match='no está vigente'):
        _veo_ceiling(before)
    assert _veo_ceiling(table_generation_rates(now=NOW)).max_usd == Decimal('0.96')
    stale_quote = {'costs': [{'priceTableSha256': before.price_table_sha256}]}
    assert quote_priced_with_current_table(stale_quote) is False


def test_the_quote_window_still_expires():
    rates = table_generation_rates(now=NOW)
    assert quote_window_ok(rates.checked_at, rates.expires_at, NOW + QUOTE_TTL - timedelta(seconds=1))
    for at in (NOW + QUOTE_TTL, NOW - timedelta(seconds=1)):
        assert not quote_window_ok(rates.checked_at, rates.expires_at, at)
        with pytest.raises(ValueError, match='no está vigente'):
            _veo_ceiling(rates, now=at)
    assert not quote_window_ok(NOW, NOW + QUOTE_TTL + timedelta(seconds=1), NOW)
    assert not quote_window_ok(NOW.replace(tzinfo=None), NOW + QUOTE_TTL, NOW)


def test_a_service_without_a_price_in_the_table_fails_closed():
    # Desde el 10-12 Lyria 3 tiene precio; Omni y Gemini TTS siguen sin él y fallan cerrados.
    request = music_request(PROJECT, 'Calm piano for a product video')
    ceiling = google_generation_cost_ceiling(_binding_for(request), '22222222-2222-4222-8222-222222222222',
                                             request, table_generation_rates(now=NOW), now=NOW)
    assert ceiling.max_usd == Decimal('0.04')
    rates = replace(table_generation_rates(now=NOW), lyria_30s_clip_usd=None)
    with pytest.raises(ValueError):
        google_generation_cost_ceiling(_binding_for(request), '22222222-2222-4222-8222-222222222222',
                                       request, rates, now=NOW)


def test_only_quotes_whose_every_line_carries_the_current_version_are_current():
    current = price_table_sha256()
    assert quote_priced_with_current_table({'costs': [{'priceTableSha256': current}] * 3})
    for snapshot in ({'costs': []}, {'costs': [{'priceTableSha256': current}, {}]}, {},
                     {'costs': [{'priceTableSha256': None}]}, None):
        assert quote_priced_with_current_table(snapshot) is False
