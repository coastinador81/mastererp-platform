"""Tabla de precios en código (S4): integridad, huella, cambio a euros y validadores por versión de la tabla.

Red interna: la prueba de verdad es la del dueño por la interfaz real (la tarjeta con «Como máximo ≈ 0,82 €»).
"""

from dataclasses import fields, replace
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from hashlib import sha256
from importlib.util import find_spec
import json

import pytest

from app import creative_price_table
from app.creative_composite_quote import (ExecutionBinding, RequestOperationBinding,
                                          canonical_json, canonical_sha256)
from app.creative_google_generation_costs import (GoogleMaximumUnavailable,
                                                  google_generation_cost_ceiling,
                                                  table_generation_rates)
from app.creative_music_contracts import music_request
from app.creative_price_table import (CRAFT_CLIP, EUR_PER_USD, GCS_CLASS_A, GCS_CLASS_B,
                                      GCS_STORAGE, GCS_TRANSFER, PRICES, QUOTE_TTL,
                                      TRANSCODER_HD, VEO_FAST, VEO_STANDARD, TablePrice,
                                      _payload, build_price_table, current_price_table,
                                      price_table_sha256, quote_priced_with_current_table,
                                      quote_window_ok, table_is_current, usd_to_eur)
from app.creative_request_fingerprint import request_snapshot_json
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
    # Solo lo que pide la cotización del vídeo de 8 s, y Veo 3.1 (ya en creative_pricing): nada sin evidencia.
    assert {item.key for item in table.prices} == {
        VEO_FAST, VEO_STANDARD, GCS_STORAGE, GCS_CLASS_A, GCS_CLASS_B, GCS_TRANSFER, TRANSCODER_HD}
    for item in table.prices:
        assert isinstance(item.usd, Decimal) and item.usd > 0
        assert item.unit.startswith('USD por ')
        assert item.source.startswith('https://cloud.google.com/')
        assert date.fromisoformat(item.observed_at) <= NOW.date()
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


@pytest.mark.parametrize('changes', [
    {'prices': ()},
    {'prices': _with_price(VEO_FAST, '0')},
    {'prices': (*PRICES, PRICES[0])},
    {'prices': tuple(replace(item, source='https://example.test/precios') if item.key == VEO_FAST
                     else item for item in PRICES)},
    {'prices': tuple(replace(item, observed_at='28-10-2026') if item.key == GCS_STORAGE
                     else item for item in PRICES)},
    {'prices': tuple(replace(item, evidence_sha256='0' * 64) if item.key == GCS_CLASS_A
                     else item for item in PRICES)},
    {'exchange': replace(EUR_PER_USD, eur_per_usd=Decimal('0'))},
    {'quote_ttl': timedelta(days=2)},
])
def test_a_table_without_evidence_or_with_bad_figures_is_not_valid(changes):
    table = _table(**changes)
    assert table.valid is False and table.sha256 == ''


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
    request = music_request(PROJECT, 'Calm piano for a product video')
    with pytest.raises(GoogleMaximumUnavailable, match='tabla vigente'):
        google_generation_cost_ceiling(_binding_for(request), '22222222-2222-4222-8222-222222222222',
                                       request, table_generation_rates(now=NOW), now=NOW)


def test_only_quotes_whose_every_line_carries_the_current_version_are_current():
    current = price_table_sha256()
    assert quote_priced_with_current_table({'costs': [{'priceTableSha256': current}] * 3})
    for snapshot in ({'costs': []}, {'costs': [{'priceTableSha256': current}, {}]}, {},
                     {'costs': [{'priceTableSha256': None}]}, None):
        assert quote_priced_with_current_table(snapshot) is False
