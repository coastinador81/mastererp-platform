"""La tarifa parcial nunca se confunde con aprobación o techo total."""

from dataclasses import replace
from decimal import Decimal

import pytest

from app.creative_pricing import veo_rate_estimate
from app.creative_video_contracts import VideoMedia, omni_request, veo_request


PROJECT = 'uonify-757ec8c3ab3245ffa45d'
IMAGE = VideoMedia('image', 'image/png', b'\x89PNG\r\n\x1a\nsynthetic')


def test_veo_audited_modes_have_published_generation_subtotal_only():
    standard = veo_rate_estimate(
        veo_request(PROJECT, 'veo-3.1-generate-001', 'Ciudad futurista'))
    fast_subject = veo_rate_estimate(
        veo_request(PROJECT, 'veo-3.1-fast-generate-001', 'Cubo azul', IMAGE))
    assert standard.amount_usd == Decimal('1.60')
    assert fast_subject.amount_usd == Decimal('0.80')
    assert len(standard.request_sha256) == 64
    assert standard.request_sha256 != fast_subject.request_sha256
    assert standard.approval_ready is False
    assert 'solo generación' in standard.scope
    assert standard.pricing_url.startswith('https://cloud.google.com/')


def test_text_video_of_8_seconds_in_16_9_is_priced_per_audited_second():
    fast = veo_rate_estimate(veo_request(
        PROJECT, 'veo-3.1-fast-generate-001', 'Zorro en la nieve', duration_seconds=8))
    assert (fast.seconds, fast.amount_usd) == (8, Decimal('0.80'))
    # 11-12 (dueño): la calidad alta del chat es Veo 3.1 a 8 s, con su fila de 0,40 $/s.
    standard_eight = veo_rate_estimate(veo_request(
        PROJECT, 'veo-3.1-generate-001', 'Zorro en la nieve', duration_seconds=8))
    assert (standard_eight.seconds, standard_eight.amount_usd) == (8, Decimal('3.20'))
    # El texto de 4 s de Veo 3.1 (planos del montaje) no cambia.
    standard_four = veo_rate_estimate(veo_request(
        PROJECT, 'veo-3.1-generate-001', 'Zorro en la nieve', duration_seconds=4))
    assert (standard_four.seconds, standard_four.amount_usd) == (4, Decimal('1.60'))
    four = veo_rate_estimate(veo_request(
        PROJECT, 'veo-3.1-fast-generate-001', 'Zorro en la nieve', duration_seconds=4))
    assert (four.seconds, four.amount_usd) == (4, Decimal('0.40'))
    assert fast.approval_ready is False


def test_unaudited_text_video_shapes_are_still_rejected():
    for changes in ({'durationSeconds': 5}, {'durationSeconds': 8.0},
                    {'durationSeconds': True}, {'aspectRatio': '1:1'}):
        request = veo_request(PROJECT, 'veo-3.1-fast-generate-001', 'Zorro', duration_seconds=8)
        changed = replace(request, body={**request.body, 'parameters': {
            **request.body['parameters'], **changes}})
        with pytest.raises(ValueError, match='distintos'):
            veo_rate_estimate(changed)
    # 12-12 (dueño): cada plano puede durar 4, 6 u 8 s y ser horizontal o vertical; misma tarifa por segundo.
    for seconds in (4, 6, 8):
        for aspect in ('16:9', '9:16'):
            estimate = veo_rate_estimate(veo_request(PROJECT, 'veo-3.1-fast-generate-001', 'Zorro',
                                                     duration_seconds=seconds, aspect_ratio=aspect))
            assert estimate.seconds == seconds and estimate.amount_usd == estimate.rate_usd_per_second * seconds
    # La referencia inline (referenceImages) sigue siendo solo de 8 s; el primer fotograma admite 4, 6 u 8.
    with pytest.raises(ValueError, match='distintos'):
        veo_rate_estimate(veo_request(PROJECT, 'veo-3.1-fast-generate-001', 'Cubo azul', IMAGE,
                                      duration_seconds=4))


def test_changed_parameters_and_omni_cannot_be_quoted_as_veo():
    request = veo_request(PROJECT, 'veo-3.1-fast-generate-001', 'Ciudad futurista')
    changed = replace(request, body={**request.body, 'parameters': {
        **request.body['parameters'], 'sampleCount': 2}})
    with pytest.raises(ValueError, match='distintos'):
        veo_rate_estimate(changed)
    with pytest.raises(ValueError, match='solo corresponde'):
        veo_rate_estimate(omni_request(PROJECT, 'Ciudad futurista', ()))
