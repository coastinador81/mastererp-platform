"""Calidades alta, media y baja por capacidad (decisión del dueño, 10-12-2026).

El cliente nunca elige modelo: elige calidad y Uonify asigna, por capacidad, el modelo que toca
HOY entre los que Google ofrece a nuestro proyecto y han pasado la prueba de humo:

- alta: el más caro (a igual precio, el más nuevo). En Google, precio más alto = modelo de
  gama más alta de esa capacidad.
- baja: el más barato (a igual precio, el más nuevo).
- media: el que queda más cerca del punto medio (media geométrica) entre alta y baja. Con solo
  dos modelos, media = baja (la estándar no debe costar como la máxima).

Solo entran modelos GA, salvo que la capacidad no tenga ninguno con precio (entonces entran los
preview). Un modelo sin precio público no entra (no se puede ordenar) salvo que sea la base.
El dueño puede fijar a mano un modelo de una calidad (``qualityPins`` en model-watch.json).
"""
from __future__ import annotations

from datetime import date
import math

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
    """{'alta', 'media', 'baja', 'order'} a partir de {id: precio}. Sin precios, las bases.
    A igual precio gana el más nuevo: fecha de lanzamiento de Google (sin fecha = recién
    salido) y después la versión."""
    released = released or {}

    def _newest(model):
        # Sin fecha en la página de ciclo de vida = recién salido (Google la añade después).
        return (released.get(model) or '~', naming.version(model),
                not naming.is_preview(model), model)

    priced = {model: price for model, price in pool.items() if price is not None}
    if not priced:
        return {**bases, 'order': [bases['alta'], bases['media'], bases['baja']],
                'priced': False}
    order = sorted(priced, key=lambda model: (priced[model], _newest(model)), reverse=True)
    high = order[0]
    low = sorted(priced, key=lambda model: (-priced[model], _newest(model)))[-1]
    if len(set(order)) <= 2 or priced[high] == priced[low]:
        middle = low
    else:
        target = math.sqrt(priced[high] * priced[low])
        middle = min((model for model in order if model not in (high, low)),
                     key=lambda model: (abs(math.log(priced[model] / target)),
                                        -priced[model]),
                     default=low)
    return {'alta': high, 'media': middle, 'baja': low, 'order': order, 'priced': True}


def compute(state: dict, today: date, pins: dict | None = None) -> dict:
    """Calidades de todas las capacidades. Los ``pins`` del dueño mandan si el modelo fijado
    está en la lista de candidatos."""
    pins = pins or {}
    result = {}
    for capability, bases in BASES.items():
        pool = candidates(capability, state, today)
        released = {model: (state.get('models') or {}).get(model, {}).get('released')
                    for model in pool}
        tiers = assign(pool, bases, released)
        for quality, model in (pins.get(capability) or {}).items():
            if quality in naming.QUALITIES and model in pool and tiers['priced']:
                tiers[quality] = model
        result[capability] = tiers
    return result
