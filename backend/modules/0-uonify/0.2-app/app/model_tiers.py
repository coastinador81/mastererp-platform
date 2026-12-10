"""Calidades alta, media y baja por capacidad (decisión del dueño, 10-12-2026).

El cliente elige calidad (o «Auto») y Uonify asigna, por capacidad, el modelo que toca HOY
entre los que Google ofrece a nuestro proyecto y han pasado la prueba de humo. Corrección del
dueño (10-12-2026, imagen: Nano Banana 3 / 2.1 / 2 Lite): manda la GENERACIÓN, no solo el precio.

- Orden de «más avanzado»: fecha de lanzamiento de Google (si no la publica aún, el día en que
  el vigilante lo vio por primera vez), luego la versión y, a igualdad, el más caro.
- alta: el más avanzado. media: el siguiente más avanzado.
- baja: el más barato de los demás (a igual precio, el más avanzado). Con dos modelos, baja =
  media (la baja no debe costar como la alta).

Así, cuando Google saca un modelo nuevo, sube solo a alta y los demás bajan un escalón.
Solo entran modelos GA, salvo que la capacidad no tenga ninguno con precio (entonces entran los
preview). Un modelo sin precio público no entra (no se puede ordenar) salvo que sea la base.
El dueño puede fijar a mano un modelo de una calidad (``qualityPins`` en model-watch.json).
"""
from __future__ import annotations

from datetime import date

from . import model_catalog as catalog
from . import model_naming as naming

BASES = naming.QUALITY_BASES
BASE_MODELS = frozenset(model for tiers in BASES.values() for model in tiers.values())


def eligible(model: str, info: dict, today: date) -> bool:
    """Probado (o base), listado por Google, no marcado como caído y sin retirada cercana."""
    if not isinstance(info, dict) or info.get('missing_since'):
        return False
    if info.get('smoke') not in ('passed', 'base'):
        return False
    return not catalog._retire_soon(info, today)


def candidates(capability: str, state: dict, today: date) -> dict:
    """{id: precio} de los modelos que pueden ocupar una calidad de esta capacidad."""
    models = state.get('models') or {}
    prices = state.get('prices') or {}
    unavailable = state.get('_unavailable') or ()
    pool = {}
    for model, info in models.items():
        if naming.capability_of(model) != capability or model in unavailable:
            continue
        if not eligible(model, info, today):
            continue
        price = prices.get(model)
        if price is None and model not in BASE_MODELS:
            continue
        pool[model] = (price, info.get('launch_stage'))
    has_ga = any(stage == 'ga' and price is not None for price, stage in pool.values())
    result = {}
    for model, (price, stage) in pool.items():
        if has_ga and stage != 'ga':
            continue  # Una preview (aunque sea la base) no compite con GA: queda de respaldo.
        result[model] = price
    return result


def assign(pool: dict, bases: dict, released: dict | None = None) -> dict:
    """{'alta', 'media', 'baja', 'order'} a partir de {id: precio} y {id: fecha de
    lanzamiento}. ``order`` va del más avanzado al menos. Sin precios, las bases."""
    released = released or {}
    priced = {model: price for model, price in pool.items() if price is not None}
    if not priced:
        return {**bases, 'order': [bases['alta'], bases['media'], bases['baja']],
                'priced': False}

    def advanced(model):
        return (released.get(model) or '~', naming.version(model),
                not naming.is_preview(model), priced[model], model)

    order = sorted(priced, key=advanced, reverse=True)
    high = order[0]
    middle = order[1] if len(order) > 1 else high
    rest = order[2:]
    low = middle
    if rest:  # El más barato de los demás; a igual precio, el primero (más avanzado).
        cheapest = min(priced[model] for model in rest)
        low = next(model for model in rest if priced[model] == cheapest)
    return {'alta': high, 'media': middle, 'baja': low, 'order': order, 'priced': True}


def compute(state: dict, today: date, pins: dict | None = None) -> dict:
    """Calidades de todas las capacidades. Los ``pins`` del dueño mandan si el modelo fijado
    está en la lista de candidatos."""
    pins = pins or {}
    result = {}
    for capability, bases in BASES.items():
        pool = candidates(capability, state, today)
        models = state.get('models') or {}
        released = {model: (models.get(model, {}).get('released')
                            or (models.get(model, {}).get('first_seen') or '')[:10] or None)
                    for model in pool}
        tiers = assign(pool, bases, released)
        for quality, model in (pins.get(capability) or {}).items():
            if quality in naming.QUALITIES and model in pool and tiers['priced']:
                tiers[quality] = model
        result[capability] = tiers
    return result
