"""Cotización del vídeo desde texto (clips-only, motor 090), en el servidor. INERTE: aún sin llamador.

Paso 2 del vídeo desde texto (dueño, 28-11-2026). Es la variante SIN FOTO de lo que hace `POST .../quote`
(creative_clips_only_quote_route), para que la herramienta de Uony del chat escrito (paso 5) cotice en el
hilo Estudio del clip dentro del mismo turno y adjunte la tarjeta «Para crear». Mismo orden que la ruta:
hilo dedicado → lista piloto → plan DRAFT (ensure) → composición sin foto (manifiesto vacío) → persistir
con el gate §H SOLO si hay techos completos → tarjeta card-safe. Además, el brief se valida antes de escribir.

Por qué no es una ruta HTTP: la dirección la escribe Uony en el servidor y su instrucción en inglés no puede
pasar por el navegador (D-PROTECCIÓN, regla 1). Al navegador solo llega la tarjeta: el título y el resumen
en español, el máximo en € (el mismo cambio conservador de la ruta) y el quoteId.

Puerta del dinero: aquí NO se autoriza ni se confirma nada. «Crear» sigue siendo la ruta authorize del
cliente (POST autenticado, sin cuerpo) más su confirmación client_explicit; el modelo no tiene herramienta
para ninguna de las dos. La conexión `c` es del llamador: ensure, ancla y persistencia van en un savepoint de
su transacción (el lock de `ensure` sigue retenido hasta su commit, B-INV-2); si algo falla, se deshace todo.
Si la conexión aún no tiene transacción abierta, psycopg abre una y la confirma al salir del bloque.
"""
from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID, uuid4

from .creative_clips_only_binding import ClipsOnlyBindingError
from .creative_clips_only_draft import ClipsOnlyDraftError
from .creative_clips_only_input_gate import (ClipsOnlyInputGateError,
                                             issue_clips_only_quote)
from .creative_clips_only_plan_bootstrap import (ClipsOnlyCloudNotReadyError,
                                                 ClipsOnlyPlanBootstrapError,
                                                 clips_only_ensure_plan_anchor,
                                                 is_estudio_clip_thread)
from .creative_clips_only_pricing import ClipsOnlyPricingError, clips_only_table_rates
from .creative_clips_only_quote_orchestration import (ClipsOnlyPlanAnchorError,
                                                      clips_only_build_text_quote_inputs)
# Mismos mensajes y mismo paso a € que la ruta de la foto: una sola fuente para lo que ve el cliente.
from .model_naming import display_name
from .creative_clips_only_quote_route import _PILOT_ONLY, _QUOTE_FAILED, _max_eur
from .creative_clips_only_text_direction import (TEXT_VIDEO_DURATION_SECONDS,
                                                 TEXT_VIDEO_RESOLUTION,
                                                 ClipsOnlyTextDirectionError,
                                                 compile_clips_only_text_batch, text_video_model,
                                                 parse_text_video_brief,
                                                 text_video_card_summary)

# El de la ruta dice «para animar la foto»; aquí no hay foto. Textos pendientes del visto bueno del dueño.
_CLOUD_NOT_READY = {'error': 'cloud_not_ready',
                    'message': 'Conecta tu Google Cloud para crear el vídeo.'}
_BRIEF_INVALID = {'error': 'brief_invalid',
                  'message': 'No se pudo preparar ese vídeo.'}


class ClipsOnlyTextQuoteError(Exception):
    """Fallo card-safe de la cotización: `detail` = {'error', 'message'}, sin trazas ni datos internos.

    En brief_invalid lleva además `fields`, {campo: motivo} sin valores (por ejemplo, {'scene': 'minors'}),
    para que el modelo corrija el brief. Es para el modelo: al navegador solo va `message`."""

    def __init__(self, detail: dict) -> None:
        super().__init__(detail['error'])
        self.detail = {'error': detail['error'], 'message': detail['message']}
        if detail.get('fields'):
            self.detail['fields'] = dict(detail['fields'])


QUALITY_LABELS = {'alta': 'Calidad alta', 'media': 'Calidad media', 'baja': 'Calidad baja'}


def _text_plan_card(thread_id: str, title: str, summary: str, aspect_ratio: str,
                    quote_id, max_eur, quality: str = 'media',
                    seconds: int = TEXT_VIDEO_DURATION_SECONDS, model: str | None = None) -> dict:
    """`estudioCard` kind='plan' card-safe, con la forma de la del clip de la foto y la escena en español."""
    return {
        'kind': 'plan', 'threadId': thread_id, 'title': title,
        'meta': {'format': ('Vídeo de calidad' if (model or '').startswith('veo-3.1-generate') or (not model and quality == 'alta')
                            else 'Vídeo rápido'), 'scenes': 1,
                 'durationSec': seconds, 'aspect': aspect_ratio,
                 'resolution': TEXT_VIDEO_RESOLUTION, 'engineLabel': 'Vídeo con IA de Google'},
        # La calidad va en el subtítulo: la 148 no admite claves nuevas en meta.
        'scenes': [{'index': 1, 'title': summary, 'subtitle': display_name(model) if model else QUALITY_LABELS[quality]}],
        'items': [{'index': 1, 'title': 'Clip', 'state': 'enCola'}],
        'maxEur': max_eur,
        'payer': 'customer_google_project',
        'quoteId': quote_id,
    }


def quote_clips_only_text_video(c, *, settings, user: dict, thread_id: str, brief,
                                now: datetime | None = None,
                                issue_request_id: UUID | None = None) -> dict:
    """Cotiza el vídeo desde texto en el hilo Estudio dedicado y devuelve su tarjeta «Para crear».

    `user`: el dueño ya autenticado (id + google_subject), nunca un dato del modelo. `thread_id`: el hilo
    dedicado `estudio-clip:<hilo del chat>`. `brief`: lo que Uony entendió (`TextVideoBrief`). El precio sale
    de la tabla de precios en código (S4), sin fichero de operador. Con techos completos, persiste la
    cotización (idempotente por `issue_request_id`) y la tarjeta lleva `quoteId` y `maxEur`; si los techos no
    validan, «sin precio» (`maxEur` y `quoteId` a None) y no persiste la cotización (el plan DRAFT del hilo sí
    queda, como en la ruta). Sin tarifa de Veo en la tabla, quote_failed y no queda nada escrito.
    Errores: `ClipsOnlyTextQuoteError` con pilot_only, brief_invalid (con `fields`), cloud_not_ready o
    quote_failed."""
    if not isinstance(thread_id, str) or not is_estudio_clip_thread(thread_id):
        raise ClipsOnlyTextQuoteError(_QUOTE_FAILED)
    # C1: mismo gate piloto que la ruta (fail-closed por ausencia), antes de cualquier escritura.
    if str(user['id']) not in getattr(settings, 'creative_upload_pilot_user_ids', ()):
        raise ClipsOnlyTextQuoteError(_PILOT_ONLY)
    try:
        parsed = parse_text_video_brief(brief)
    except ClipsOnlyTextDirectionError as exc:
        # Qué campos fallan y por qué (p. ej., personas), sin valores: el modelo corrige el brief (M2).
        raise ClipsOnlyTextQuoteError({**_BRIEF_INVALID, 'fields': exc.fields}) from None
    now = now or datetime.now(timezone.utc)
    request_id = issue_request_id or uuid4()
    # Tarifas de la tabla de precios en código, igual que la ruta: si los techos no validan ⇒ «sin precio».
    generation_rates, infrastructure_rates = clips_only_table_rates(now=now)
    quote_id = None
    with c.transaction():
        try:
            clips_only_ensure_plan_anchor(c, user=user, thread_id=thread_id)
        except ClipsOnlyCloudNotReadyError:
            raise ClipsOnlyTextQuoteError(_CLOUD_NOT_READY) from None
        except ClipsOnlyPlanBootstrapError:
            raise ClipsOnlyTextQuoteError(_QUOTE_FAILED) from None
        try:
            _, readiness, snapshots = clips_only_build_text_quote_inputs(
                c, user=user, thread_id=thread_id, brief=parsed,
                compile_batch=compile_clips_only_text_batch,
                issue_request_id=request_id, now=now,
                generation_rates=generation_rates,
                infrastructure_rates=infrastructure_rates)
        except (ClipsOnlyPlanAnchorError, ClipsOnlyInputGateError, ClipsOnlyDraftError,
                ClipsOnlyBindingError, ClipsOnlyPricingError, ValueError):
            raise ClipsOnlyTextQuoteError(_QUOTE_FAILED) from None
        if readiness.complete:
            # Con techos reales: persistir con el gate §H en la misma transacción (manifiesto vacío).
            try:
                view = issue_clips_only_quote(c, user, request_id, readiness, snapshots)
            except (ClipsOnlyInputGateError, ValueError):
                raise ClipsOnlyTextQuoteError(_QUOTE_FAILED) from None
            quote_id = view['quoteId']
    max_eur = _max_eur(readiness.max_total_usd) if readiness.complete else None
    card = text_video_card_summary(parsed)
    return _text_plan_card(thread_id, card.title, card.summary, parsed.aspectRatio,
                           quote_id, max_eur, parsed.quality, parsed.durationSeconds,
                           text_video_model(parsed.quality, parsed.model) if parsed.model else None)
