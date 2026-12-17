"""Un segundo POST para una imagen cuando Google responde con un 5xx explícito (15-12-2026, ai-dev).

Una imagen (Nano Banana) es una llamada síncrona: Google la entrega en la misma respuesta. Un 500/502/503/504 explícito
significa que no la entregó, y Vertex solo factura las respuestas 200, así que repetir una vez no cobra dos veces. Antes,
ese 5xx dejaba el trabajo `unknown` y la tarjeta «creándose». Timeout o red siguen siendo `unknown` sin repetir (el
transporte no ve respuesta que pruebe que no se generó). Vídeo, voz y música no se repiten nunca aquí.

Va como envoltorio de la sesión HTTP del handler de generación: el transporte sigue enviando «un POST» y clasifica la
respuesta que recibe (la segunda, si hubo reintento).
"""
from __future__ import annotations

import re
import time

from .creative_image_contracts import IMAGE_MODELS

IMAGE_RETRY_STATUS = frozenset({500, 502, 503, 504})
IMAGE_RETRY_WAIT_SECONDS = 2.0
_IMAGE_ENDPOINT = re.compile(r'^https://aiplatform\.googleapis\.com/v1/projects/[^/]+/locations/[^/]+'
                             r'/publishers/google/models/(?P<model>[^/:]+):generateContent$')


def is_image_endpoint(url) -> bool:
    match = _IMAGE_ENDPOINT.match(url) if isinstance(url, str) else None
    return bool(match and match.group('model') in IMAGE_MODELS)


class ImageRetrySession:
    """La sesión de siempre; un POST de imagen con 5xx explícito se repite una sola vez con el mismo cuerpo."""

    def __init__(self, session):
        self._session = session

    def request(self, method, url, **options):
        response = self._session.request(method, url, **options)
        if (method == 'POST' and is_image_endpoint(url)
                and getattr(response, 'status_code', None) in IMAGE_RETRY_STATUS):
            response.close()
            time.sleep(IMAGE_RETRY_WAIT_SECONDS)
            response = self._session.request(method, url, **options)
        return response

    def __getattr__(self, name):
        return getattr(self._session, name)
