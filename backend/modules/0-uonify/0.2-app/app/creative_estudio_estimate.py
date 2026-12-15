"""Precio máximo aproximado de la próxima pieza, para el panel «Ajustes de la próxima pieza» (boceto v3).

Usa la misma tabla de precios, las mismas fórmulas y el mismo redondeo al céntimo que la cotización: tarifa del
modelo de esa calidad × segundos del plano (vídeo) o la imagen 1K con su texto (imagen), más el Storage y la
transferencia de una pieza. Es orientativo: el precio que manda es el de la tarjeta «Para crear», que Uony calcula
con la indicación concreta. No cotiza, no guarda nada y no gasta.
"""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import ROUND_CEILING, Decimal

_CENT = Decimal('0.01')
# Indicación larga y unas fotos de referencia: el peor caso habitual de una imagen de Estudio.
_IMAGE_PROMPT = 'x' * 1800
# Fotos de referencia del peor caso habitual (dos Elementos de 3 fotos). Sin ellas el panel salía por debajo de la
# tarjeta de Uony (0,09 € frente a 0,10 € con el @KheledAutomatic, 12-12-2026): el panel nunca debe prometer menos.
_IMAGE_REFERENCES = 6


def _cent(value: Decimal) -> Decimal:
    return Decimal('0.00') if value == 0 else value.quantize(_CENT, rounding=ROUND_CEILING)


def _infrastructure_usd(usage, now: datetime) -> Decimal:
    from .creative_infrastructure_costs import infrastructure_amounts, table_infrastructure_rates
    amounts = infrastructure_amounts(usage, table_infrastructure_rates(now=now))
    return sum((_cent(value) for value in amounts.values()), Decimal('0.00')) + usage.craft_compute_max_usd


def video_estimate_usd(quality: str, seconds: int, *, now: datetime, model: str | None = None) -> Decimal:
    from .creative_clips_only_pricing import clips_only_clip_usage_ceiling
    from .creative_clips_only_text_direction import text_video_model
    from .creative_google_generation_costs import table_generation_rates
    rate = table_generation_rates(now=now).veo_audio_720p_per_second_usd[text_video_model(quality, model)]
    return _cent(rate * seconds) + _infrastructure_usd(clips_only_clip_usage_ceiling(), now)


def image_estimate_usd(quality: str, *, now: datetime, model: str | None = None) -> Decimal:
    from .creative_estudio_image import image_model
    from .creative_estudio_media import media_usage_ceiling
    from .creative_google_generation_costs import _image_maximum, table_generation_rates
    from .creative_image_contracts import image_request
    from .creative_planning import AUDITED_PROJECT
    request = image_request(AUDITED_PROJECT, image_model(quality, model), _IMAGE_PROMPT, aspect_ratio='16:9')
    rates = table_generation_rates(now=now)
    amount, _usage = _image_maximum(request, rates)
    from .model_catalog import canonical_model
    rated = request.model if request.model in rates.image_input_tokens else canonical_model(request.model)
    references = (Decimal(_IMAGE_REFERENCES * rates.image_input_tokens[rated])
                  * rates.image_input_per_million_usd[rated] / Decimal(1_000_000))
    return _cent(amount + references) + _infrastructure_usd(media_usage_ceiling('image'), now)


def next_piece_estimate_eur(kind: str, quality: str, seconds: int, count: int = 1,
                            *, now: datetime | None = None, model: str | None = None) -> str | None:
    """«0.62»: el máximo aproximado en euros de `count` piezas, o None si la tabla no da precio."""
    from .creative_price_table import usd_to_eur
    now = now or datetime.now(timezone.utc)
    try:
        if kind not in ('image', 'video'):
            return None  # Voz y música: el precio exacto lo da la tarjeta de Uony.
        usd = (image_estimate_usd(quality, now=now, model=model) if kind == 'image'
               else video_estimate_usd(quality, seconds, now=now, model=model))
        return str(usd_to_eur(usd * count))
    except Exception:  # Sin tarifa vigente no se enseña un precio inventado: el panel lo dice.
        return None
