"""Pruebas de humo del vigilante de modelos (``model_watch.py``).

Una generación mínima por modalidad con la MISMA petición que usa Uonify en producción, solo
cambiando el id del modelo. Nunca registra tokens, respuestas ni contenido.
"""
from __future__ import annotations

from decimal import Decimal
import time

import requests

from . import model_catalog as catalog


class WatchError(Exception):
    """La pasada no puede seguir (sin credencial, Google no responde...)."""


# Coste máximo estimado de una prueba de humo por modalidad (USD). Conservador: se descuenta del
# tope ANTES de probar, aunque la prueba real cueste menos.
PROBE_COST_USD = {
    'text': Decimal('0.02'), 'live': Decimal('0.05'), 'image': Decimal('0.20'),
    'speech': Decimal('0.05'), 'video': Decimal('1.50'),
}
# Familias con prueba de humo que reproduce la petición de producción. Omni (otra API),
# Lyria (sin recuperación en el proveedor) y la transcripción en directo (necesita audio) se
# descubren y se avisan, pero no se prueban ni se cambian solas.
PROBED_FAMILIES = frozenset({'gemini-flash', 'gemini-flash-lite', 'gemini-pro', 'gemini-live',
                             'veo-fast', 'veo', 'nano-banana', 'flash-image', 'pro-image',
                             'gemini-tts'})
VIDEO_POLL_SECONDS = 15
VIDEO_POLL_LIMIT = 40  # 10 minutos


class Prober:
    """Una generación mínima por modalidad, con la forma de petición de producción."""

    def __init__(self, http=requests, sleep=time.sleep):
        self.http = http
        self.sleep = sleep

    def probe(self, alias: catalog.Alias, model: str, token: str, project: str) -> bool:
        modality = catalog.FAMILIES[alias.family].modality
        method = getattr(self, '_' + modality, None)
        if method is None:
            raise NotImplementedError(modality)
        return method(alias, model, token, project)

    @staticmethod
    def can_probe(alias: catalog.Alias) -> bool:
        return (alias.family in PROBED_FAMILIES
                and catalog.FAMILIES[alias.family].modality in PROBE_COST_USD)

    @staticmethod
    def cost(alias: catalog.Alias) -> Decimal:
        return PROBE_COST_USD[catalog.FAMILIES[alias.family].modality]

    def _post(self, url, token, body, timeout=120):
        response = self.http.post(url, json=body, timeout=timeout,
                                  headers={'Authorization': 'Bearer ' + token})
        if response.status_code != 200:
            raise WatchError(f'prueba_http_{response.status_code}')
        return response.json()

    def _text(self, alias, model, token, project):
        from .uony_provider import UonyProvider
        efforts = ('low', 'medium') if alias.name == 'chat.ligero' else ('medium',)
        for effort in efforts:
            text, _usage = UonyProvider().generate(
                token, project,
                [{'role': 'user', 'parts': [{'text': 'Prueba técnica de conexión. '
                                                     'Responde únicamente: Listo.'}]}],
                {}, model=model, effort=effort)
            if not isinstance(text, str) or not text.strip():
                return False
        return True

    def _live(self, alias, model, token, project):
        import asyncio
        from google import genai
        from google.oauth2.credentials import Credentials

        async def run():
            # Misma location que la voz de producción (UonyLiveGateway / VertexLive: 'eu').
            client = genai.Client(vertexai=True, project=project, location='eu',
                                  credentials=Credentials(token=token))
            path = f'projects/{project}/locations/eu/publishers/google/models/{model}'
            async with client.aio.live.connect(
                    model=path, config={'response_modalities': ['AUDIO']}) as session:
                await session.send_client_content(
                    turns={'role': 'user', 'parts': [{'text': 'Di solo: listo.'}]},
                    turn_complete=True)
                async for message in session.receive():
                    content = getattr(message, 'server_content', None)
                    if content is not None and (getattr(content, 'model_turn', None)
                                                or getattr(content, 'turn_complete', False)):
                        return True
            return False

        return asyncio.run(asyncio.wait_for(run(), timeout=60))

    def _image(self, alias, model, token, project):
        from .creative_image_contracts import image_request
        request = image_request(project, alias.base, 'Un círculo azul sobre fondo blanco.')
        data = self._post(request.endpoint.replace(f'/models/{alias.base}:',
                                                   f'/models/{model}:'), token, request.body)
        for candidate in data.get('candidates') or ():
            for part in (candidate.get('content') or {}).get('parts') or ():
                inline = part.get('inlineData') if isinstance(part, dict) else None
                if (isinstance(inline, dict) and str(inline.get('mimeType', '')).startswith('image/')
                        and inline.get('data')):
                    return True
        return False

    def _speech(self, alias, model, token, project):
        from .creative_voiceover_contracts import voiceover_request
        request = voiceover_request(project, 'Hola, esto es una prueba.')
        data = self._post(request.endpoint.replace(f'/models/{alias.base}:',
                                                   f'/models/{model}:'), token, request.body)
        for candidate in data.get('candidates') or ():
            for part in (candidate.get('content') or {}).get('parts') or ():
                inline = part.get('inlineData') if isinstance(part, dict) else None
                if (isinstance(inline, dict) and str(inline.get('mimeType', '')).startswith('audio/')
                        and inline.get('data')):
                    return True
        return False

    def _video(self, alias, model, token, project):
        from .creative_video_contracts import veo_request
        request = veo_request(project, alias.base, 'Una taza blanca sobre una mesa de madera.',
                              duration_seconds=4)
        endpoint = request.endpoint.replace(f'/models/{alias.base}:', f'/models/{model}:')
        operation = self._post(endpoint, token, request.body).get('name')
        if not isinstance(operation, str) or f'/models/{model}/operations/' not in operation:
            return False
        fetch = endpoint.replace(':predictLongRunning', ':fetchPredictOperation')
        for _ in range(VIDEO_POLL_LIMIT):
            self.sleep(VIDEO_POLL_SECONDS)
            data = self._post(fetch, token, {'operationName': operation}, timeout=60)
            if data.get('done') is not True:
                continue
            if data.get('error'):
                return False
            videos = (data.get('response') or {}).get('videos') or ()
            return any(isinstance(item, dict) and item.get('mimeType') == 'video/mp4'
                       and (item.get('bytesBase64Encoded') or item.get('gcsUri'))
                       for item in videos)
        return False
