"""El precio aproximado del panel sale de la misma tabla y el mismo redondeo que la tarjeta «Para crear»."""
from datetime import date, datetime, timedelta, timezone

import pytest

from app.creative_estudio_estimate import next_piece_estimate_eur
from app.creative_price_table import VEO_FAST, current_price_table


def _now():
    observed = date.fromisoformat(current_price_table().price(VEO_FAST).observed_at)
    return datetime.combine(observed + timedelta(days=3), datetime.min.time(), timezone.utc)


@pytest.mark.parametrize('seconds, eur', [(4, '0.42'), (6, '0.62'), (8, '0.82')])
def test_the_video_estimate_matches_the_card_of_the_same_shot(seconds, eur):
    # Mismas cifras que test_creative_clips_only_text_quote (Veo 3.1 Fast + 0,02 $ de Storage y transferencia).
    assert next_piece_estimate_eur('video', 'media', seconds, now=_now()) == eur


def test_count_multiplies_and_image_has_a_price():
    assert next_piece_estimate_eur('video', 'media', 8, 3, now=_now()) == '2.46'
    image = next_piece_estimate_eur('image', 'media', 8, now=_now())
    assert image is not None and 0 < float(image) < 1


def test_without_a_price_table_there_is_no_estimate(monkeypatch):
    import app.creative_estudio_estimate as estimate
    monkeypatch.setattr(estimate, 'video_estimate_usd', lambda *a, **k: (_ for _ in ()).throw(ValueError('sin tabla')))
    assert next_piece_estimate_eur('video', 'media', 8, now=_now()) is None


def test_the_image_estimate_counts_reference_photos_so_it_is_never_below_the_card():
    # 12-12-2026: el panel daba 0,09 € y la tarjeta con el @KheledAutomatic (3 fotos) 0,10 €.
    import app.creative_estudio_estimate as estimate
    with_refs = estimate.image_estimate_usd('media', now=_now())
    original = estimate._IMAGE_REFERENCES
    try:
        estimate._IMAGE_REFERENCES = 0
        without = estimate.image_estimate_usd('media', now=_now())
    finally:
        estimate._IMAGE_REFERENCES = original
    assert with_refs > without
    assert float(next_piece_estimate_eur('image', 'alta', 8, now=_now())) >= 0.10
