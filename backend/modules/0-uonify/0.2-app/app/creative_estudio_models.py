"""Los modelos que el cliente puede elegir en Estudio, como en Flow (decisión del dueño, 12-12-2026).

Sustituye a «Alta / Media / Baja»: en «Ajustes de la próxima pieza» el cliente elige el tipo de pieza (imagen, vídeo,
voz o música) y el modelo, con su nombre, para qué sirve y su precio. La primera opción es siempre «Auto (Uony)»:
Uonify elige el modelo (la calidad media del catálogo vivo).

La lista sale de los contratos que Estudio sabe cotizar y crear hoy (los modelos con director y precio en la tabla),
así que crece sola cuando un contrato admite un modelo nuevo; nunca se ofrece un modelo que fallaría al crear.

  GET /api/uony/estudio/models → {image: [...], video: [...], voice: [...], music: [...]}
"""
from __future__ import annotations

from fastapi import APIRouter, Request

from .model_naming import display_name
from .onboarding import require_user

AUTO = 'auto'
KINDS = ('image', 'video', 'voice', 'music')
AUTO_PURPOSE = {
    'image': 'Uony elige el modelo de imagen que mejor encaja con lo que pides.',
    'video': 'Uony elige el modelo de vídeo que mejor encaja con lo que pides.',
    'voice': 'Uony elige la voz con IA de Google.',
    'music': 'Uony elige el modelo de música con IA de Google.',
}
# Para qué sirve cada modelo, en palabras del cliente. Uno nuevo sin texto aquí sale con el genérico de su tipo.
_PURPOSE = {
    'gemini-nano-banana-3': 'La imagen más avanzada de Google: máximo detalle y fidelidad al producto.',
    'gemini-nano-banana-2.1': 'Muy buena calidad y más rápida: ideal para probar varias ideas.',
    'gemini-3.1-flash-lite-image': 'La más rápida y económica, para bocetos y pruebas.',
    'gemini-3-pro-image': 'Alta calidad, con texto legible en la imagen.',
    'gemini-3.1-flash-image': 'Calidad y rapidez equilibradas.',
    'veo-3.1-generate-001': 'El vídeo de más calidad de Google, con sonido. Planos de 4, 6 u 8 s.',
    'veo-3.1-fast-generate-001': 'Vídeo con sonido más rápido y económico. Planos de 4, 6 u 8 s.',
    'gemini-2.5-flash-tts': 'Voz en off natural en español de España, con varias voces.',
    'lyria-3-clip-preview': 'Música instrumental original de unos 30 s para tus vídeos.',
}
# Orden de la lista: primero la generación más avanzada (decisión del 10-12: manda la generación, no el precio).
# Un modelo que no está aquí va detrás, del más caro al más económico.
_RANK = ('gemini-nano-banana-3', 'gemini-3-pro-image', 'gemini-nano-banana-2.1', 'gemini-3.1-flash-image',
         'gemini-3.1-flash-lite-image', 'veo-3.1-generate-001', 'veo-3.1-fast-generate-001')
_GENERIC = {'image': 'Imagen con IA de Google.', 'video': 'Vídeo con IA de Google.',
            'voice': 'Voz con IA de Google.', 'music': 'Música con IA de Google.'}


def creatable(kind: str) -> tuple[str, ...]:
    """Los ids que Estudio sabe cotizar y crear hoy para ese tipo de pieza."""
    if kind == 'image':
        from .creative_estudio_image import image_models
        return tuple(sorted(image_models()))
    if kind == 'video':
        from .creative_clips_only_text_direction import _TEXT_MODELS
        return tuple(sorted(_TEXT_MODELS))
    if kind == 'voice':
        from .creative_voiceover_contracts import MODEL
        return (MODEL,)
    if kind == 'music':
        from .creative_music_contracts import MODEL
        return (MODEL,)
    return ()


def valid_model(kind: str, model: str) -> bool:
    return model == AUTO or model in creatable(kind)


def durations(kind: str, model: str) -> list[int]:
    """Segundos de plano que admite el modelo elegido (Veo 3.1 y Fast: 4, 6 u 8). Solo vídeo."""
    if kind != 'video':
        return []
    from .creative_estudio_next_piece import video_durations
    return video_durations('media', None if model == AUTO else model)


def _estimate(kind: str, model: str | None, seconds: int) -> str | None:
    from .creative_estudio_estimate import next_piece_estimate_eur
    return next_piece_estimate_eur(kind, 'media', seconds, model=model)


def options(kind: str) -> list[dict]:
    """«Auto (Uony)» y después los modelos, del más avanzado al más económico."""
    seconds = 8
    models = [{'id': model, 'name': display_name(model),
               'purpose': _PURPOSE.get(model, _GENERIC[kind]),
               'estimateEur': _estimate(kind, model, seconds),
               'durations': durations(kind, model)}
              for model in creatable(kind)]
    models.sort(key=lambda item: (_RANK.index(item['id']) if item['id'] in _RANK else len(_RANK),
                                  -float(item['estimateEur'] or 0), item['name']))
    auto = {'id': AUTO, 'name': 'Auto (Uony)', 'purpose': AUTO_PURPOSE[kind],
            'estimateEur': _estimate(kind, None, seconds), 'durations': durations(kind, AUTO)}
    return [auto, *models]


def routes(settings, database):
    router = APIRouter(prefix='/api/uony/estudio')

    @router.get('/models')
    def get_models(request: Request):
        with database.connect() as c:
            require_user(c, request)
        return {kind: options(kind) for kind in KINDS}

    return router
