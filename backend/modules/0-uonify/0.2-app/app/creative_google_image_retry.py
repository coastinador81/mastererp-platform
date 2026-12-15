"""Un segundo POST para una imagen cuando Google responde con un 5xx explícito (15-12-2026, ai-dev).

Una imagen (Nano Banana) es una llamada síncrona: Google la entrega en la misma respuesta. Un 500/502/503/504 explícito
significa que no la entregó, y Vertex solo factura las respuestas 200, así que repetir una vez no cobra dos veces. Antes,
ese 5xx dejaba el trabajo `unknown` y la tarjeta «creándose». Timeout o red siguen siendo `unknown` sin repetir: ahí no
hay respuesta que pruebe que no se generó. Los demás tipos (Veo, Omni, voz, música) no se repiten nunca aquí.
"""
from __future__ import annotations

import time

from .creative_image_contracts import ImageRequest

IMAGE_RETRY_STATUS = frozenset({500, 502, 503, 504})
IMAGE_RETRY_WAIT_SECONDS = 2.0


def post(session, request, headers: dict, body: dict):
    """El POST del transporte; para una imagen con 5xx explícito, uno más (solo uno) con el mismo cuerpo."""
    response = session.request('POST', request.endpoint, headers=headers, json=body,
                               timeout=(10, 120), allow_redirects=False)
    if isinstance(request, ImageRequest) and getattr(response, 'status_code', None) in IMAGE_RETRY_STATUS:
        response.close()
        time.sleep(IMAGE_RETRY_WAIT_SECONDS)
        response = session.request('POST', request.endpoint, headers=headers, json=body,
                                   timeout=(10, 120), allow_redirects=False)
    return response
