"""Piezas SÍNCRONAS del Estudio sobre el motor 090 del clip: imagen, voz en off y música (10-12-2026).

Lo común a las tres, que solo cambian en su director (brief → petición Google) y su tarjeta: draft, snapshot,
UNA operación, binding con sus límites, techo de uso de infraestructura y la cotización persistida con el gate §H
en la transacción del llamador, en el hilo Estudio dedicado y para la lista piloto. Es la misma cadena que el vídeo
desde texto (creative_clips_only_text_quote); cambia que Google devuelve los bytes en la respuesta (sin LRO): el
worker los sube al staging del intento (creative_inline_media_staging) y storage_adopt los adopta.

PURO salvo `quote_estudio_media`, que escribe en la transacción del llamador. No autoriza ni gasta.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID, uuid4

from .creative_clips_only_binding import ClipsOnlyBindingError
from .creative_clips_only_draft import ClipsOnlyDraftError
from .creative_clips_only_input_gate import (ClipsOnlyInputGateError, clips_only_build_manifest_from_assets,
                                            issue_clips_only_quote)
from .creative_clips_only_plan_bootstrap import (ClipsOnlyCloudNotReadyError,
                                                 ClipsOnlyPlanBootstrapError,
                                                 clips_only_ensure_plan_anchor,
                                                 is_estudio_clip_thread)
from .creative_clips_only_pricing import ClipsOnlyPricingError, clips_only_cost_ceilings, clips_only_table_rates
from .creative_clips_only_quote_orchestration import (ClipsOnlyPlanAnchorError, clips_only_plan_anchor,
                                                      clips_only_persistence_snapshots)
from .creative_clips_only_quote_route import _PILOT_ONLY, _QUOTE_FAILED, _max_eur
from .creative_clips_only_recipe import clips_only_edit_recipe
from .creative_composite_quote import (ExecutionBinding, RequestOperationBinding, canonical_sha256,
                                       composite_quote_readiness)
from .creative_execution_draft import CreativeExecutionDraft, _canonical, _finish
from .creative_execution_operations import _operation
from .creative_google_durable_usage import GoogleDurableWorkflowCeiling, google_durable_usage_ceiling
from .creative_media_limits import MediaLimits, valid_media_limits
from .creative_planning import AUDITED_PROJECT
from .creative_request_fingerprint import fingerprint

# Descriptor del motor de GENERACIÓN del binding: ni montaje ni id de modelo crudo.
_ENGINE = 'media_generation'
_ENGINE_VERSION = '1'
# Medio de cada pieza → (medio del draft, operación del binding, unidad).
MEDIA = {
    'image': ('imagen', 'image_generation', 'image-01'),
    'voice': ('voz', 'voice_generation', 'voice-01'),
    'music': ('música', 'music_generation', 'music-01'),
}
# Techo de uso de UNA pieza (holgado): bytes de salida, staging + destino canónico + manifiesto, 7 días.
_OUTPUT_BYTES = {'image': 16 * 1024 * 1024, 'voice': 8 * 1024 * 1024, 'music': 8 * 1024 * 1024}
_MANIFEST_BYTES = 64 * 1024
_RETENTION_DAYS = 7
_MISSING = ('claim durable del intento y cierre succeeded/failed/unknown',
            'asset final con ownership, revisión y recibo de almacenamiento')


class EstudioMediaError(ValueError):
    """Fail-closed: la dirección de la pieza no es válida (no se cotiza nada).

    `fields`: {campo: motivo} del brief, sin valores, para que Uony lo corrija."""

    def __init__(self, message: str, fields: dict[str, str] | None = None) -> None:
        super().__init__(message)
        self.fields = dict(fields or {})


@dataclass(frozen=True)
class DirectedEstudioMedia:
    """La pieza dirigida: una sola petición síncrona, con la identidad del director y la de esta dirección."""
    kind: str                      # image | voice | music
    director_version: str
    director_source_sha256: str
    brief: object
    request: object
    request_sha256: str
    strategy_sha256: str
    limits: MediaLimits


def directed_media(kind: str, *, director_version: str, director_source_sha256: str, brief, request,
                   strategy: dict, limits: MediaLimits) -> DirectedEstudioMedia:
    if kind not in MEDIA or not isinstance(limits, MediaLimits) or limits.kind != kind:
        raise EstudioMediaError('La pieza dirigida no es válida.')
    # 11-12: solo la imagen admite entradas (las fotos de referencia del cliente); voz y música, ninguna.
    if getattr(request, 'input_manifest', ()) not in ((), None) and kind != 'image':
        raise EstudioMediaError('Esta pieza no admite entradas.')
    return DirectedEstudioMedia(kind, director_version, director_source_sha256, brief, request,
                                fingerprint(request).sha256, canonical_sha256(strategy), limits)


def _draft_value(directed: DirectedEstudioMedia):
    if not isinstance(directed, DirectedEstudioMedia):
        raise ClipsOnlyDraftError('La pieza dirigida no es válida.')
    if fingerprint(directed.request).sha256 != directed.request_sha256:
        raise ClipsOnlyDraftError('La petición cambió desde su dirección.')
    group = canonical_sha256({'requests': [directed.request_sha256], 'strategySha256': directed.strategy_sha256})
    value = {
        'schemaVersion': 1, 'medium': MEDIA[directed.kind][0], 'project': AUDITED_PROJECT,
        'recipe': clips_only_edit_recipe()['kind'], 'model': directed.request.model,
        'skillVersion': directed.director_version, 'skillSourceSha256': directed.director_source_sha256,
        'strategySha256': directed.strategy_sha256, 'requestHashes': (directed.request_sha256,),
        'requestGroupSha256': group, 'limits': directed.limits.payload(),
    }
    # El precio autoritativo es el de la cotización (techos de la tabla); el draft no fija subtotal.
    return value, Decimal('0'), _MISSING


def media_draft(directed: DirectedEstudioMedia) -> CreativeExecutionDraft:
    value, amount, missing = _draft_value(directed)
    return _finish(value, amount, missing)


def media_execution_snapshot_json(directed: DirectedEstudioMedia) -> str:
    """El snapshot persistido cuyo sha256 == draft.snapshot_sha256 (mismo dict, mismo canónico que `_finish`)."""
    value, amount, missing = _draft_value(directed)
    return _canonical({**value, 'knownGenerationComponentUsd': str(amount), 'currency': 'USD',
                       'completeMaximumUsd': None, 'missingForMaximum': missing})


def media_operations(draft: CreativeExecutionDraft, directed: DirectedEstudioMedia
                     ) -> tuple[RequestOperationBinding, ...]:
    medium, operation, unit = MEDIA[directed.kind]
    if (not isinstance(draft, CreativeExecutionDraft) or draft.medium != medium
            or draft.request_hashes != (directed.request_sha256,) or draft.model != directed.request.model):
        raise ClipsOnlyDraftError('La operación no corresponde al draft.')
    return (_operation(draft, 1, unit, operation, directed.request),)


def media_binding(draft: CreativeExecutionDraft, operations, *, plan_id: str, plan_revision: int,
                  source_plan_sha256: str, input_manifest_sha256: str, limits: MediaLimits) -> ExecutionBinding:
    """El ExecutionBinding de UNA pieza. Fail-closed: una sola operación de su medio, límites del allowset y
    ancla de plan DRAFT válida."""
    if not isinstance(limits, MediaLimits) or not valid_media_limits(limits):
        raise ClipsOnlyBindingError('Los límites de la pieza no están en el allowset.')
    medium, operation, _unit = MEDIA[limits.kind]
    if not isinstance(draft, CreativeExecutionDraft) or draft.medium != medium:
        raise ClipsOnlyBindingError('El draft no corresponde a la pieza.')
    if (not isinstance(operations, tuple) or len(operations) != 1
            or not isinstance(operations[0], RequestOperationBinding)
            or operations[0].kind != operation):
        raise ClipsOnlyBindingError('La pieza admite una sola operación de su medio.')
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
        draft.request_group_sha256, operations, _ENGINE, _ENGINE_VERSION, operation,
        canonical_sha256(limits.payload()))


def media_usage_ceiling(kind: str):
    """Uso de infraestructura de UNA pieza: sin sondeo (la respuesta es síncrona)."""
    return google_durable_usage_ceiling(GoogleDurableWorkflowCeiling(
        output_count=1, artifact_count=2, output_bytes=_OUTPUT_BYTES[kind],
        manifest_bytes=_MANIFEST_BYTES, retention_days=_RETENTION_DAYS,
        poll_requests=0, reconciliation_reads=8, cleanup_operations=4)).infrastructure


class EstudioMediaQuoteError(Exception):
    """Fallo card-safe de la cotización: `detail` = {'error', 'message'[, 'fields']}."""

    def __init__(self, detail: dict) -> None:
        super().__init__(detail['error'])
        self.detail = {'error': detail['error'], 'message': detail['message']}
        if detail.get('fields'):
            self.detail['fields'] = dict(detail['fields'])


def quote_estudio_media(c, *, settings, user: dict, thread_id: str, brief, parse, compile_, card,
                        cloud_not_ready: dict, brief_invalid: dict, now: datetime | None = None,
                        issue_request_id: UUID | None = None, asset_ids: tuple = ()) -> dict:
    """Cotiza UNA pieza en el hilo Estudio dedicado y devuelve su tarjeta «Para crear» (sin proyectar).

    `parse(brief)` valida (lanza EstudioMediaError con fields); `compile_(parsed, project=...)` devuelve la
    DirectedEstudioMedia; `card(thread_id, parsed, quote_id, max_eur)` la tarjeta. Mismo orden y puertas que el
    vídeo desde texto. Con techos completos persiste la cotización (idempotente por `issue_request_id`); si no
    validan, la tarjeta sale «sin precio» y no se persiste nada más que el plan DRAFT del hilo."""
    if not isinstance(thread_id, str) or not is_estudio_clip_thread(thread_id):
        raise EstudioMediaQuoteError(_QUOTE_FAILED)
    if str(user['id']) not in getattr(settings, 'creative_upload_pilot_user_ids', ()):
        raise EstudioMediaQuoteError(_PILOT_ONLY)
    try:
        parsed = parse(brief)
    except EstudioMediaError as exc:
        raise EstudioMediaQuoteError({**brief_invalid, 'fields': exc.fields}) from None
    now = now or datetime.now(timezone.utc)
    request_id = issue_request_id or uuid4()
    generation_rates, infrastructure_rates = clips_only_table_rates(now=now)
    quote_id = None
    with c.transaction():
        try:
            clips_only_ensure_plan_anchor(c, user=user, thread_id=thread_id)
        except ClipsOnlyCloudNotReadyError:
            raise EstudioMediaQuoteError(cloud_not_ready) from None
        except ClipsOnlyPlanBootstrapError:
            raise EstudioMediaQuoteError(_QUOTE_FAILED) from None
        try:
            anchor = clips_only_plan_anchor(c, user_id=user['id'], google_subject=user['google_subject'],
                                            thread_id=thread_id)
            directed = compile_(parsed, project=anchor.project_id)
            draft = media_draft(directed)
            operations = media_operations(draft, directed)
            # 11-12: las fotos propias del cliente que hacen de referencia (solo la imagen las usa).
            manifest: list = (clips_only_build_manifest_from_assets(c, owner_id=str(user['id']),
                                                                    asset_ids=asset_ids) if asset_ids else [])
            binding = media_binding(
                draft, operations, plan_id=anchor.plan_id, plan_revision=anchor.plan_revision,
                source_plan_sha256=anchor.source_plan_sha256,
                input_manifest_sha256=canonical_sha256(manifest), limits=directed.limits)
            try:
                ceilings = clips_only_cost_ceilings(binding, directed.request, media_usage_ceiling(directed.kind),
                                                    generation_rates=generation_rates,
                                                    infrastructure_rates=infrastructure_rates, now=now)
            except ValueError:
                ceilings = ()   # «sin precio», nunca un máximo sin evidencia
            readiness = composite_quote_readiness(binding, ceilings, now=now)
            snapshots = clips_only_persistence_snapshots(
                plan_anchor=anchor, execution_snapshot_json=media_execution_snapshot_json(directed),
                input_manifest=manifest, limits=directed.limits)
        except (ClipsOnlyPlanAnchorError, ClipsOnlyInputGateError, ClipsOnlyDraftError, ClipsOnlyBindingError,
                ClipsOnlyPricingError, EstudioMediaError, ValueError):
            raise EstudioMediaQuoteError(_QUOTE_FAILED) from None
        if readiness.complete:
            try:
                view = issue_clips_only_quote(c, user, request_id, readiness, snapshots)
            except (ClipsOnlyInputGateError, ValueError):
                raise EstudioMediaQuoteError(_QUOTE_FAILED) from None
            quote_id = view['quoteId']
    max_eur = _max_eur(readiness.max_total_usd) if readiness.complete else None
    return card(thread_id, parsed, quote_id, max_eur)
