"""Imagen desde texto del Estudio (Nano Banana), sobre el motor 090 del clip. Director y cotización.

Paso 1 del plan «Activar vídeo, imagen, voz y música en Estudio» (dueña, 10-12-2026): el cliente le pide a Uony
en el chat escrito una imagen (por ejemplo, la foto de su producto en un escenario) y Uony rellena
`TextImageBrief`. Con eso, este módulo compone EN EL SERVIDOR:
  * la instrucción para el modelo de imagen EN INGLÉS, con su plantilla y sus límites (sin marcas ajenas, sin
    personas reales conocidas, sin testimonios ni precios inventados);
  * la tarjeta «Para crear» en español (título, la imagen en una frase, el formato y el máximo en €).

Es la misma cadena que el vídeo desde texto (creative_clips_only_text_quote): hilo Estudio dedicado → lista
piloto → plan DRAFT (ensure) → dirección → draft → operación `image_generation` → binding → techos de la tabla de
precios en código → cotización persistida con el gate §H en la misma transacción. Cambia lo que se genera: una
`ImageRequest` síncrona (1 imagen a 1K) en lugar de un clip de Veo. La autorización, la confirmación
client_explicit del cliente, el despacho del worker y la entrega son las del clip.

D-PROTECCIÓN (regla 1): la instrucción en inglés no sale del servidor. Al navegador solo va la tarjeta: título y
resumen en español (comprobados card-safe), proporción, «1K», el máximo en € y el quoteId.

El modelo se pide por alias (`imagen.rapida`, model_catalog): hoy Nano Banana 2.1, el único con precio en la tabla.
PURO salvo `quote_estudio_text_image`, que escribe en la transacción del llamador. No autoriza ni gasta.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from typing import Literal
from uuid import UUID, uuid4

from pydantic import Field, ValidationError, ValidationInfo, field_validator

from .conversation_forms import ui_length
from .creative_clips_only_binding import ClipsOnlyBindingError
from .creative_clips_only_draft import ClipsOnlyDraftError
from .creative_clips_only_input_gate import ClipsOnlyInputGateError, issue_clips_only_quote
from .creative_clips_only_plan_bootstrap import (ClipsOnlyCloudNotReadyError,
                                                 ClipsOnlyPlanBootstrapError,
                                                 clips_only_ensure_plan_anchor,
                                                 is_estudio_clip_thread)
from .creative_clips_only_pricing import ClipsOnlyPricingError, clips_only_cost_ceilings, clips_only_table_rates
from .creative_clips_only_quote_orchestration import (ClipsOnlyPlanAnchorError, clips_only_plan_anchor,
                                                      clips_only_persistence_snapshots)
from .creative_clips_only_quote_route import _PILOT_ONLY, _QUOTE_FAILED, _max_eur
from .creative_clips_only_recipe import clips_only_edit_recipe
from .creative_clips_only_text_direction import _clean_text
from .creative_composite_quote import (ExecutionBinding, RequestOperationBinding, canonical_sha256,
                                       composite_quote_readiness)
from .creative_execution_draft import CreativeExecutionDraft, _canonical, _finish
from .creative_execution_operations import _operation
from .creative_google_durable_usage import GoogleDurableWorkflowCeiling, google_durable_usage_ceiling
from .creative_image_contracts import VERIFIED_IMAGE_SIZE, ImageRequest, image_request
from .creative_media_limits import IMAGE_ASPECTS, MediaLimits, image_limits
from .creative_planning import AUDITED_PROJECT
from .creative_request_fingerprint import fingerprint
from .model_catalog import resolve_model
from .onboarding import StrictBody

IMAGE_ALIAS = 'imagen.rapida'
IMAGE_OPERATION = 'image_generation'
# Descriptor del motor de GENERACIÓN del binding: ni montaje ni id de modelo crudo.
_ENGINE = 'media_generation'
_ENGINE_VERSION = '1'
_UNIT = 'image-01'
_ASPECT_WORDS = {'1:1': 'square 1:1', '4:5': 'vertical 4:5', '3:4': 'vertical 3:4', '4:3': 'horizontal 4:3',
                 '16:9': 'wide horizontal 16:9', '9:16': 'tall vertical 9:16'}

# --- Plantilla de la instrucción (inglés, SOLO servidor). Cambiarla cambia la identidad del director.
_OPENING = 'Create one photorealistic, high-quality image.'
_LIMITS = (
    'Do not add any brand, logo, trademark or label that is not described.',
    'Do not depict real, famous or identifiable people.',
    'No testimonials, reviews, ratings, prices, discounts or claims about results.',
    'Do not invent product features, certifications or interface states.',
    'Keep plausible physics: support, contact shadows, reflections and scale.',
)
_DIRECTOR = 'estudio_text_image_director'
_DIRECTOR_VERSION = 'estudio-text-image/1'
_DIRECTOR_SOURCE_SHA256 = canonical_sha256({
    'director': _DIRECTOR, 'version': _DIRECTOR_VERSION, 'schemaVersion': 1, 'alias': IMAGE_ALIAS,
    'imageSize': VERIFIED_IMAGE_SIZE, 'opening': _OPENING, 'limits': list(_LIMITS),
    'aspects': _ASPECT_WORDS,
})
_CARD_TEXT_MAX = {'titleEs': 80, 'summaryEs': 120}
_REASONS = {'missing': 'missing', 'string_too_short': 'too_short', 'string_too_long': 'too_long',
            'extra_forbidden': 'not_allowed', 'literal_error': 'invalid'}

# Techo de uso de UNA imagen (holgado): ≤ 16 MiB de PNG, staging + destino canónico + manifiesto, 7 días.
_IMAGE_OUTPUT_BYTES = 16 * 1024 * 1024
_IMAGE_MANIFEST_BYTES = 64 * 1024
_IMAGE_RETENTION_DAYS = 7


class EstudioImageError(ValueError):
    """Fail-closed: la dirección de la imagen no es válida (no se cotiza nada).

    `fields`: {campo: motivo} del brief, sin valores, para que Uony lo corrija."""

    def __init__(self, message: str, fields: dict[str, str] | None = None) -> None:
        super().__init__(message)
        self.fields = dict(fields or {})


class _BriefRule(ValueError):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class TextImageBrief(StrictBody):
    """Lo que Uony entiende de la imagen que pide el cliente. Los campos de la escena van EN INGLÉS (para el
    modelo de imagen, se quedan en el servidor); `titleEs` y `summaryEs`, EN ESPAÑOL (para la tarjeta)."""
    subject: str = Field(min_length=8, max_length=400)          # qué se ve: el producto o sujeto principal
    setting: str = Field(min_length=8, max_length=400)          # dónde: fondo, superficie, lugar
    composition: str = Field(min_length=8, max_length=300)      # encuadre y punto de vista
    lighting: str = Field(min_length=8, max_length=300)         # luz
    style: str = Field(min_length=8, max_length=300)            # estilo, color y acabado
    aspectRatio: Literal['1:1', '4:5', '3:4', '4:3', '16:9', '9:16'] = '1:1'
    titleEs: str = Field(min_length=3, max_length=_CARD_TEXT_MAX['titleEs'])
    summaryEs: str = Field(min_length=8, max_length=_CARD_TEXT_MAX['summaryEs'])

    @field_validator('subject', 'setting', 'composition', 'lighting', 'style', 'titleEs', 'summaryEs',
                     mode='before')
    @classmethod
    def plain_text(cls, value):
        return _clean_text(value) if isinstance(value, str) else value

    @field_validator('titleEs', 'summaryEs')
    @classmethod
    def fits_the_card(cls, value: str, info: ValidationInfo) -> str:
        if ui_length(value) > _CARD_TEXT_MAX[info.field_name]:
            raise _BriefRule('too_long')
        return value


def _failures(exc: ValidationError) -> dict[str, str]:
    failures: dict[str, str] = {}
    for error in exc.errors():
        loc = error.get('loc') or ('brief',)
        field = loc[0] if loc[0] in TextImageBrief.model_fields else 'brief'
        rule = (error.get('ctx') or {}).get('error')
        reason = rule.reason if isinstance(rule, _BriefRule) else _REASONS.get(error['type'], 'invalid')
        failures.setdefault(field, reason)
    return dict(sorted(failures.items())) or {'brief': 'invalid'}


def parse_text_image_brief(brief: TextImageBrief | dict) -> TextImageBrief:
    """Valida el brief (campos extra, longitudes, texto llano y tarjeta). Fail-closed y sin eco de valores."""
    if isinstance(brief, TextImageBrief):
        return brief
    if not isinstance(brief, dict):
        raise EstudioImageError('La dirección de la imagen debe ser un objeto.', {'brief': 'invalid'})
    try:
        return TextImageBrief.model_validate(brief)
    except ValidationError as exc:
        fields = _failures(exc)
        raise EstudioImageError('Dirección de imagen no válida: ' + ', '.join(fields), fields) from None


def _sentence(text: str) -> str:
    return text if text.endswith(('.', '!', '?')) else text + '.'


def _prompt(brief: TextImageBrief) -> str:
    return ' '.join((
        _OPENING,
        f'Subject: {_sentence(brief.subject)}',
        f'Setting: {_sentence(brief.setting)}',
        f'Composition: {_sentence(brief.composition)} Format: {_ASPECT_WORDS[brief.aspectRatio]}.',
        f'Lighting: {_sentence(brief.lighting)}',
        f'Style: {_sentence(brief.style)}',
        *_LIMITS))


@dataclass(frozen=True)
class DirectedEstudioImage:
    """La imagen dirigida: una sola petición síncrona, con la identidad del director y la de esta dirección."""
    director_version: str
    director_source_sha256: str
    brief: TextImageBrief
    request: ImageRequest
    request_sha256: str
    strategy_sha256: str


def compile_estudio_text_image(brief: TextImageBrief | dict, *, project: str) -> DirectedEstudioImage:
    """Dirección «imagen desde texto»: 1 imagen a 1K con el modelo del alias `imagen.rapida`, sin entradas."""
    parsed = parse_text_image_brief(brief)
    if project != AUDITED_PROJECT:
        raise EstudioImageError('El proyecto Google no coincide con la capacidad auditada.')
    prompt = _prompt(parsed)
    try:
        request = image_request(project, resolve_model(IMAGE_ALIAS), prompt, aspect_ratio=parsed.aspectRatio)
    except ValueError as exc:
        raise EstudioImageError('La petición de imagen no es válida.') from exc
    if request.input_manifest:
        raise EstudioImageError('La imagen desde texto no admite entradas.')
    strategy = canonical_sha256({
        'schemaVersion': 1, 'kind': 'estudio_text_image', 'directorVersion': _DIRECTOR_VERSION,
        'brief': parsed.model_dump(mode='json'), 'prompt': prompt})
    return DirectedEstudioImage(_DIRECTOR_VERSION, _DIRECTOR_SOURCE_SHA256, parsed, request,
                                fingerprint(request).sha256, strategy)


def _draft_value(directed: DirectedEstudioImage):
    if not isinstance(directed, DirectedEstudioImage):
        raise ClipsOnlyDraftError('La imagen dirigida no es válida.')
    if fingerprint(directed.request).sha256 != directed.request_sha256:
        raise ClipsOnlyDraftError('La petición de imagen cambió desde su dirección.')
    group = canonical_sha256({'requests': [directed.request_sha256], 'strategySha256': directed.strategy_sha256})
    value = {
        'schemaVersion': 1, 'medium': 'imagen', 'project': AUDITED_PROJECT,
        'recipe': clips_only_edit_recipe()['kind'], 'model': directed.request.model,
        'skillVersion': directed.director_version, 'skillSourceSha256': directed.director_source_sha256,
        'strategySha256': directed.strategy_sha256, 'requestHashes': (directed.request_sha256,),
        'requestGroupSha256': group, 'aspectRatio': directed.brief.aspectRatio,
        'imageSize': VERIFIED_IMAGE_SIZE,
    }
    missing = ('claim durable del intento y cierre succeeded/failed/unknown',
               'asset final con ownership, revisión y recibo de almacenamiento')
    # El precio autoritativo es el de la cotización (techos de la tabla); el draft no fija subtotal.
    return value, Decimal('0'), missing


def estudio_image_draft(directed: DirectedEstudioImage) -> CreativeExecutionDraft:
    value, amount, missing = _draft_value(directed)
    return _finish(value, amount, missing)


def estudio_image_execution_snapshot_json(directed: DirectedEstudioImage) -> str:
    """El snapshot persistido cuyo sha256 == draft.snapshot_sha256 (mismo dict, mismo canónico que `_finish`)."""
    value, amount, missing = _draft_value(directed)
    return _canonical({**value, 'knownGenerationComponentUsd': str(amount), 'currency': 'USD',
                       'completeMaximumUsd': None, 'missingForMaximum': missing})


def estudio_image_operations(draft: CreativeExecutionDraft, directed: DirectedEstudioImage
                             ) -> tuple[RequestOperationBinding, ...]:
    if (not isinstance(draft, CreativeExecutionDraft) or draft.medium != 'imagen'
            or draft.request_hashes != (directed.request_sha256,) or draft.model != directed.request.model):
        raise ClipsOnlyDraftError('La operación de imagen no corresponde al draft.')
    return (_operation(draft, 1, _UNIT, IMAGE_OPERATION, directed.request),)


def estudio_media_binding(draft: CreativeExecutionDraft, operations, *, plan_id: str, plan_revision: int,
                          source_plan_sha256: str, input_manifest_sha256: str,
                          limits: MediaLimits) -> ExecutionBinding:
    """El ExecutionBinding de UNA pieza de medios (hoy, una imagen). Fail-closed: una sola operación
    `image_generation`, límites del allowset y ancla de plan DRAFT válida."""
    if not isinstance(draft, CreativeExecutionDraft) or draft.medium != 'imagen':
        raise ClipsOnlyBindingError('El draft no es un draft de imagen válido.')
    if (not isinstance(operations, tuple) or len(operations) != 1
            or not isinstance(operations[0], RequestOperationBinding)
            or operations[0].kind != IMAGE_OPERATION):
        raise ClipsOnlyBindingError('La imagen admite una sola operación image_generation.')
    if not isinstance(limits, MediaLimits) or limits.payload() != image_limits(limits.aspect_ratio).payload():
        raise ClipsOnlyBindingError('Los límites de la imagen no están en el allowset.')
    try:
        valid_plan = str(UUID(str(plan_id))) == plan_id
    except (ValueError, TypeError):
        valid_plan = False
    if not (valid_plan and isinstance(plan_revision, int) and not isinstance(plan_revision, bool)
            and plan_revision >= 1):
        raise ClipsOnlyBindingError('El ancla del plan (DRAFT) no es válida.')
    return ExecutionBinding(
        plan_id, plan_revision, source_plan_sha256, draft.snapshot_sha256,
        canonical_sha256(clips_only_edit_recipe()), input_manifest_sha256,
        draft.request_group_sha256, operations, _ENGINE, _ENGINE_VERSION, IMAGE_OPERATION,
        canonical_sha256(limits.payload()))


def estudio_image_usage_ceiling():
    """Uso de infraestructura de UNA imagen: sin sondeo (la respuesta es síncrona)."""
    return google_durable_usage_ceiling(GoogleDurableWorkflowCeiling(
        output_count=1, artifact_count=2, output_bytes=_IMAGE_OUTPUT_BYTES,
        manifest_bytes=_IMAGE_MANIFEST_BYTES, retention_days=_IMAGE_RETENTION_DAYS,
        poll_requests=0, reconciliation_reads=8, cleanup_operations=4)).infrastructure


def image_card(thread_id: str, brief: TextImageBrief, quote_id, max_eur) -> dict:
    """`estudioCard` kind='plan' card-safe de la imagen (cabe en la 148: sin durationSec ni escenas de vídeo)."""
    return {
        'kind': 'plan', 'threadId': thread_id, 'title': brief.titleEs,
        'meta': {'format': 'Imagen', 'scenes': 1, 'aspect': brief.aspectRatio,
                 'resolution': VERIFIED_IMAGE_SIZE, 'engineLabel': 'Imagen con IA de Google'},
        'scenes': [{'index': 1, 'title': brief.summaryEs}],
        'items': [{'index': 1, 'title': 'Imagen', 'state': 'enCola'}],
        'maxEur': max_eur,
        'payer': 'customer_google_project',
        'quoteId': quote_id,
    }


_CLOUD_NOT_READY = {'error': 'cloud_not_ready', 'message': 'Conecta tu Google Cloud para crear la imagen.'}
_BRIEF_INVALID = {'error': 'brief_invalid', 'message': 'No se pudo preparar esa imagen.'}


class EstudioImageQuoteError(Exception):
    """Fallo card-safe de la cotización: `detail` = {'error', 'message'[, 'fields']}."""

    def __init__(self, detail: dict) -> None:
        super().__init__(detail['error'])
        self.detail = {'error': detail['error'], 'message': detail['message']}
        if detail.get('fields'):
            self.detail['fields'] = dict(detail['fields'])


def quote_estudio_text_image(c, *, settings, user: dict, thread_id: str, brief,
                             now: datetime | None = None, issue_request_id: UUID | None = None) -> dict:
    """Cotiza la imagen en el hilo Estudio dedicado y devuelve su tarjeta «Para crear» (sin proyectar).

    Mismo orden y mismas puertas que `quote_clips_only_text_video`. Con techos completos persiste la cotización
    (idempotente por `issue_request_id`); si no validan, la tarjeta sale «sin precio» y no se persiste nada más
    que el plan DRAFT del hilo."""
    if not isinstance(thread_id, str) or not is_estudio_clip_thread(thread_id):
        raise EstudioImageQuoteError(_QUOTE_FAILED)
    if str(user['id']) not in getattr(settings, 'creative_upload_pilot_user_ids', ()):
        raise EstudioImageQuoteError(_PILOT_ONLY)
    try:
        parsed = parse_text_image_brief(brief)
    except EstudioImageError as exc:
        raise EstudioImageQuoteError({**_BRIEF_INVALID, 'fields': exc.fields}) from None
    now = now or datetime.now(timezone.utc)
    request_id = issue_request_id or uuid4()
    generation_rates, infrastructure_rates = clips_only_table_rates(now=now)
    quote_id = None
    with c.transaction():
        try:
            clips_only_ensure_plan_anchor(c, user=user, thread_id=thread_id)
        except ClipsOnlyCloudNotReadyError:
            raise EstudioImageQuoteError(_CLOUD_NOT_READY) from None
        except ClipsOnlyPlanBootstrapError:
            raise EstudioImageQuoteError(_QUOTE_FAILED) from None
        try:
            anchor = clips_only_plan_anchor(c, user_id=user['id'], google_subject=user['google_subject'],
                                            thread_id=thread_id)
            directed = compile_estudio_text_image(parsed, project=anchor.project_id)
            draft = estudio_image_draft(directed)
            operations = estudio_image_operations(draft, directed)
            manifest: list = []
            limits = image_limits(parsed.aspectRatio)
            binding = estudio_media_binding(
                draft, operations, plan_id=anchor.plan_id, plan_revision=anchor.plan_revision,
                source_plan_sha256=anchor.source_plan_sha256,
                input_manifest_sha256=canonical_sha256(manifest), limits=limits)
            try:
                ceilings = clips_only_cost_ceilings(binding, directed.request, estudio_image_usage_ceiling(),
                                                    generation_rates=generation_rates,
                                                    infrastructure_rates=infrastructure_rates, now=now)
            except ValueError:
                ceilings = ()   # «sin precio», nunca un máximo sin evidencia
            readiness = composite_quote_readiness(binding, ceilings, now=now)
            snapshots = clips_only_persistence_snapshots(
                plan_anchor=anchor, execution_snapshot_json=estudio_image_execution_snapshot_json(directed),
                input_manifest=manifest, limits=limits)
        except (ClipsOnlyPlanAnchorError, ClipsOnlyInputGateError, ClipsOnlyDraftError, ClipsOnlyBindingError,
                ClipsOnlyPricingError, EstudioImageError, ValueError):
            raise EstudioImageQuoteError(_QUOTE_FAILED) from None
        if readiness.complete:
            try:
                view = issue_clips_only_quote(c, user, request_id, readiness, snapshots)
            except (ClipsOnlyInputGateError, ValueError):
                raise EstudioImageQuoteError(_QUOTE_FAILED) from None
            quote_id = view['quoteId']
    max_eur = _max_eur(readiness.max_total_usd) if readiness.complete else None
    return image_card(thread_id, parsed, quote_id, max_eur)
