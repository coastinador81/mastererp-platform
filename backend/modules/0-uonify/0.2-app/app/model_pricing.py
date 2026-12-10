"""Precios públicos de Vertex AI por modelo, leídos de la página de precios de Google.

Sirven para ordenar los modelos de cada capacidad de más caro a más barato y asignar las
calidades alta, media y baja (decisión del dueño, 10-12-2026). Solo se comparan precios DENTRO
de una capacidad, así que basta con una cifra de referencia por modelo:

- chat: salida de texto por 1M de tokens; imagen: salida de imagen por 1M; Omni: salida de vídeo
  por 1M; Veo y Lyria: la primera tarifa de la fila (por segundo o por pieza).
- Si una fila lleva fecha («through November 30, 2026», «Starting December 1, 2026») solo cuenta
  la que está en vigor hoy.
- La primera tabla en la que aparece un modelo es la tarifa estándar; las siguientes (prioridad,
  lotes...) se ignoran.

Nunca lanza: si la página cambia y no se entiende, devuelve lo que pudo leer (o nada) y las
calidades se quedan como estaban.
"""
from __future__ import annotations

from datetime import date
import html
import logging
import re

import requests

from . import model_naming as naming

logger = logging.getLogger('uonify.model_watch')

PRICING_URL = 'https://cloud.google.com/vertex-ai/generative-ai/pricing'

_PRICE = re.compile(r'\$\s?(\d+(?:\.\d+)?)')
_MONTHS = {name: index for index, name in enumerate(
    ('january', 'february', 'march', 'april', 'may', 'june', 'july', 'august', 'september',
     'october', 'november', 'december'), start=1)}
_NOTE = re.compile(r'(through|until|starting|from)\s+([a-z]+)\s+(\d{1,2}),?\s+(\d{4})', re.I)
# Fila de referencia por capacidad (texto que debe aparecer en la fila).
_OUTPUT_ROW = {'chat': 'text output', 'imagen': 'image output', 'video_omni': 'video output',
               'voz_off': 'output'}


def _cells(row_html: str):
    return [' '.join(html.unescape(re.sub(r'<[^>]+>', ' ', cell)).split())
            for cell in re.findall(r'<t[hd][^>]*>(.*?)</t[hd]>', row_html, re.S)]


def in_effect(name: str, today: date) -> bool:
    """False si el nombre lleva una fecha de vigencia que no cubre hoy."""
    for word, month, day, year in _NOTE.findall(name or ''):
        number = _MONTHS.get(month.lower())
        if number is None:
            continue
        try:
            when = date(int(year), number, int(day))
        except ValueError:
            continue
        if word.lower() in ('through', 'until') and today > when:
            return False
        if word.lower() in ('starting', 'from') and today < when:
            return False
    return True


def clean_name(name: str) -> str:
    """Quita notas, asteriscos y llamadas de pie: «Gemini 4 Carbon* through ...» -> «Gemini 4
    Carbon»; «Gemini 3.8 Flash TTS (Preview) Starting ...» -> «Gemini 3.8 Flash TTS»."""
    text = re.sub(r'\[\d+\]', ' ', name or '')
    text = re.sub(r'\((?:preview|ga|experimental)\)', ' ', text, flags=re.I)
    text = re.sub(r'\(?\s*(through|until|starting|from)\b.*$', ' ', text, flags=re.I)
    text = text.split('*', 1)[0]
    return ' '.join(text.split())


def _reference_price(capability: str, rows):
    wanted = _OUTPUT_ROW.get(capability)
    if wanted:
        for row in rows:
            if wanted in ' '.join(row).lower():
                found = _PRICE.findall(' '.join(row[1:]))
                if found:
                    return float(found[0])
    for row in rows:
        found = _PRICE.findall(' '.join(row[1:]))
        if found:
            return float(found[0])
    return None


def parse_prices(page_html: str, today: date) -> dict:
    """{id: precio de referencia en USD} de la página de precios. Ids propuestos por nombre
    (``model_naming.display_to_ids``); el vigilante solo usa los que Google confirma."""
    prices = {}
    for table in re.findall(r'<table.*?</table>', page_html or '', re.S):
        groups, current = [], None
        for row_html in re.findall(r'<tr.*?</tr>', table, re.S):
            cells = _cells(row_html)
            if not cells:
                continue
            if cells[0]:
                ids = naming.display_to_ids(clean_name(cells[0]))
                current = (cells[0], ids, []) if ids else None
                if current:
                    groups.append(current)
            if current:
                current[2].append(cells)
        for name, ids, rows in groups:
            if not in_effect(name, today):
                continue
            for model in ids:
                if model in prices:
                    continue  # La primera tabla es la tarifa estándar.
                price = _reference_price(naming.capability_of(model), rows)
                if price is not None and price > 0:
                    prices[model] = price
    return prices


def fetch_prices(today: date, http=requests) -> dict:
    try:
        response = http.get(PRICING_URL, timeout=30)
        if response.status_code != 200:
            logger.warning('model_watch_pricing_http status=%s', response.status_code)
            return {}
        return parse_prices(response.text, today)
    except requests.RequestException as error:
        logger.warning('model_watch_pricing_failed error_class=%s', type(error).__name__)
        return {}
