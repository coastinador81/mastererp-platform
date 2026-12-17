"""Vídeo de un plano del storyboard a partir de su imagen de partida (piloto automático del Estudio, 10-12-2026).

Método de la dueña: storyboard cinematográfico → imagen de partida buena de cada plano → vídeo de ese plano. La
imagen la crea Nano Banana en el Estudio (creative_estudio_image) y queda ADOPTADA en el 089. Para animarla con
el mismo motor que «animar la foto» (Veo 3.1 Fast, primer fotograma), la imagen tiene que ser un input PROPIO del
cliente en `creative_owned_inputs`, que es lo único que acepta la puerta de inputs de Google:

  1. `promote_generated_image`: el trabajo de la imagen es del dueño y está «ready»; su única revisión vigente
     (la MISMA lectura que la entrega al Drive) es PNG o JPEG; se registra create-only como input propio con
     origin 'generated'. Sin copia: el objeto adoptado ya vive en `creative/users/{dueño}/assets/{asset}/{sha}`,
     la ruta que exige `_receipt_path`, y su generación queda fijada en la fila (inmutable por la 132).
  2. La cotización es la de «animar la foto» (clips_only_build_quote_inputs + compile_clips_only_animation_batch)
     con la acción, la cámara y el sonido del plano como guía; mismo gate piloto, hilo Estudio dedicado y §H.

Uony lo pide con `prepare_shot_video` (solo valida en memoria); el servidor cotiza en `finish()` bajo el lease del
turno. El gasto sigue siendo el clic «Crear» del cliente. D-PROTECCIÓN: al modelo, solo el número de la imagen.
"""
from __future__ import annotations

import logging
from functools import partial
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Literal
from uuid import NAMESPACE_URL, uuid5

from pydantic import Field, ValidationError, ValidationInfo, field_validator

from .conversation_forms import ui_length
from .creative_clips_only_binding import ClipsOnlyBindingError
from .creative_clips_only_clip_status import quote_job_status
from .creative_clips_only_direction import compile_clips_only_animation_batch
from .creative_clips_only_draft import ClipsOnlyDraftError
from .creative_clips_only_drive_delivery_store import (ClipsOnlyDriveDeliveryStoreError,
                                                       clips_only_resolve_adopted_clip)
from .creative_clips_only_frame_resolver import ClipsOnlyFrameResolverError
from .creative_clips_only_input_gate import ClipsOnlyInputGateError, issue_clips_only_quote
from .creative_clips_only_owned_input import ClipsOnlyOwnedInputError, clips_only_record_owned_input
from .creative_clips_only_plan_bootstrap import (ClipsOnlyCloudNotReadyError, ClipsOnlyPlanBootstrapError,
                                                 clips_only_ensure_plan_anchor, estudio_clip_thread_id,
                                                 is_estudio_clip_thread)
from .creative_clips_only_pricing import clips_only_table_rates
from .creative_clips_only_quote_orchestration import ClipsOnlyPlanAnchorError, clips_only_build_quote_inputs
from .creative_clips_only_quote_route import _PILOT_ONLY, _QUOTE_FAILED, _max_eur
from .creative_clips_only_text_direction import _clean_text
from .creative_estudio_card import EstudioCardError, project_estudio_card, thread_fits_card
from .creative_estudio_media import EstudioMediaQuoteError
from .creative_veo_first_frame import FRAME_MODELS
from .creative_text_video_tool import _card_safe, _model_view
from .model_naming import display_name
from .onboarding import StrictBody

logger = logging.getLogger(__name__)

TOOL_NAME = 'prepare_shot_video'
PENDING_REPLY = 'Te preparo la tarjeta del vídeo de este plano con su precio.'
_PIECES = 12                       # las mismas que lista get_estudio_progress
_IMAGE_MIMES = ('image/png', 'image/jpeg')
_ASSET_NAMESPACE = uuid5(NAMESPACE_URL, 'uonify:creative:generated-image-input:v1')   # FIJO: idempotencia
_CARD_TEXT_MAX = {'titleEs': 80, 'summaryEs': 120}
_REASONS = {'missing': 'missing', 'string_too_short': 'too_short', 'string_too_long': 'too_long',
            'extra_forbidden': 'not_allowed', 'literal_error': 'invalid', 'int_parsing': 'invalid',
            'greater_than_equal': 'invalid', 'less_than_equal': 'invalid', 'int_type': 'invalid'}


class ShotVideoError(Exception):
    def __init__(self, message: str, fields: dict[str, str] | None = None) -> None:
        super().__init__(message)
        self.fields = dict(fields or {})


class _BriefRule(ValueError):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class ShotVideoBrief(StrictBody):
    """El vídeo de un plano: qué imagen de partida (su número en get_estudio_progress) y qué pasa en él."""
    imageOrder: int = Field(ge=1, le=_PIECES)
    action: str = Field(min_length=8, max_length=300)     # qué se mueve
    camera: str = Field(min_length=4, max_length=160)     # movimiento de cámara
    sound: str = Field(min_length=3, max_length=160)      # sonido ambiente o efectos, sin voces
    # 12-12: 16:9 o 9:16 (la imagen de partida se crea con la misma proporción) y 4, 6 u 8 s por plano.
    aspectRatio: Literal['16:9', '9:16'] = '16:9'
    durationSeconds: Literal[4, 6, 8] = 8
    # 12-12 (como Flow): el Veo elegido en los ajustes. Lo pone el servidor (apply_next_piece), nunca Uony:
    # no está en la declaración de la herramienta. None = Auto (Veo 3.1 Fast).
    model: str | None = Field(None, max_length=80, pattern=r'^[a-z0-9.\-]+$')
    titleEs: str = Field(min_length=3, max_length=_CARD_TEXT_MAX['titleEs'])
    summaryEs: str = Field(min_length=8, max_length=_CARD_TEXT_MAX['summaryEs'])

    @field_validator('action', 'camera', 'sound', 'titleEs', 'summaryEs', mode='before')
    @classmethod
    def plain_text(cls, value):
        return _clean_text(value) if isinstance(value, str) else value

    @field_validator('titleEs', 'summaryEs')
    @classmethod
    def fits_the_card(cls, value: str, info: ValidationInfo) -> str:
        if ui_length(value) > _CARD_TEXT_MAX[info.field_name]:
            raise _BriefRule('too_long')
        return value


def parse_shot_video_brief(brief) -> ShotVideoBrief:
    if isinstance(brief, ShotVideoBrief):
        return brief
    if not isinstance(brief, dict):
        raise ShotVideoError('La dirección del plano debe ser un objeto.', {'brief': 'invalid'})
    try:
        return ShotVideoBrief.model_validate(brief)
    except ValidationError as exc:
        fields: dict[str, str] = {}
        for error in exc.errors():
            loc = error.get('loc') or ('brief',)
            field = loc[0] if loc[0] in ShotVideoBrief.model_fields else 'brief'
            rule = (error.get('ctx') or {}).get('error')
            fields.setdefault(field, rule.reason if isinstance(rule, _BriefRule)
                              else _REASONS.get(error['type'], 'invalid'))
        raise ShotVideoError('Dirección del plano no válida.', dict(sorted(fields.items()))) from None


def shot_guidance(brief: ShotVideoBrief) -> str:
    """La guía del plano para el director de «animar la foto» (acotada por su esquema)."""
    return f'{brief.action} Cámara: {brief.camera}. Sonido: {brief.sound}, sin voces ni música añadida.'


def generated_image_asset_id(owner_id: str, sha256: str) -> str:
    return str(uuid5(_ASSET_NAMESPACE, f'{owner_id}:{sha256}'))


def _image_job(c, user: dict, thread_id: str, order: int, now: datetime) -> str:
    """El trabajo de la imagen número `order` del hilo (mismo orden que get_estudio_progress), lista."""
    rows = c.execute(
        '''SELECT id, expires_at, quote_snapshot FROM creative_execution_quotes
           WHERE user_id=%s AND thread_id=%s ORDER BY expires_at DESC LIMIT %s''',
        (str(user['id']), thread_id, _PIECES)).fetchall()
    rows = list(reversed(rows))
    if not 1 <= order <= len(rows):
        raise ShotVideoError('Esa imagen no existe en esta conversación.', {'imageOrder': 'invalid'})
    row = rows[order - 1]
    operations = ((row['quote_snapshot'] or {}).get('execution') or {}).get('requestOperations') or []
    if not operations or operations[0].get('kind') != 'image_generation':
        raise ShotVideoError('Esa pieza no es una imagen.', {'imageOrder': 'invalid'})
    status = quote_job_status(c, user, row, now)
    if status.get('status') != 'ready' or not status.get('jobId'):
        raise ShotVideoError('Esa imagen todavía no está lista.', {'imageOrder': 'not_ready'})
    return status['jobId']


def promote_generated_image(c, *, owner_id: str, job_id: str) -> str:
    """Registra la imagen adoptada del trabajo como input propio 'generated' y devuelve su id. Idempotente."""
    try:
        adopted = clips_only_resolve_adopted_clip(c, user_id=owner_id, job_id=job_id)
    except ClipsOnlyDriveDeliveryStoreError:
        raise ShotVideoError('La imagen no es única y vigente.') from None
    receipt = adopted.receipt
    if receipt.mime_type not in _IMAGE_MIMES:
        raise ShotVideoError('Esa pieza no es una imagen PNG o JPEG.')
    existing = c.execute(
        '''SELECT id, kind, authorization_state FROM creative_owned_inputs WHERE user_id=%s AND sha256=%s''',
        (owner_id, receipt.sha256)).fetchone()
    if existing:
        if existing['kind'] != 'image' or existing['authorization_state'] != 'allowed':
            raise ShotVideoError('Esa imagen no se puede usar como imagen de partida.')
        return str(existing['id'])
    try:
        return clips_only_record_owned_input(
            c, owner_id=owner_id, asset_id=generated_image_asset_id(owner_id, receipt.sha256),
            receipt=receipt, origin='generated', kind='image')
    except ClipsOnlyOwnedInputError:
        raise ShotVideoError('No se pudo preparar la imagen de partida.') from None


def shot_card(thread_id: str, brief: ShotVideoBrief, quote_id, max_eur) -> dict:
    return {
        'kind': 'plan', 'threadId': thread_id, 'title': brief.titleEs,
        'meta': {'format': 'Vídeo de un plano', 'scenes': 1, 'durationSec': brief.durationSeconds, 'aspect': brief.aspectRatio,
                 'resolution': '720p', 'engineLabel': 'Vídeo con IA de Google'},
        'scenes': [{'index': 1, 'title': brief.summaryEs,
                    'subtitle': display_name(brief.model) if brief.model in FRAME_MODELS else 'Auto (Uony)'}],
        'items': [{'index': 1, 'title': 'Plano', 'state': 'enCola'}],
        'maxEur': max_eur, 'payer': 'customer_google_project', 'quoteId': quote_id,
    }


_CLOUD_NOT_READY = {'error': 'cloud_not_ready', 'message': 'Conecta tu Google Cloud para crear el vídeo.'}
_BRIEF_INVALID = {'error': 'brief_invalid', 'message': 'No se pudo preparar el vídeo de ese plano.'}
_NOT_READY = {'error': 'image_not_ready', 'message': 'La imagen de ese plano todavía no está lista.'}


def quote_estudio_shot_video(c, *, settings, user: dict, thread_id: str, brief, now: datetime | None = None,
                             issue_request_id=None) -> dict:
    """Cotiza el vídeo de un plano desde su imagen generada y devuelve su tarjeta «Para crear»."""
    if not isinstance(thread_id, str) or not is_estudio_clip_thread(thread_id):
        raise EstudioMediaQuoteError(_QUOTE_FAILED)
    if str(user['id']) not in getattr(settings, 'creative_upload_pilot_user_ids', ()):
        raise EstudioMediaQuoteError(_PILOT_ONLY)
    try:
        parsed = parse_shot_video_brief(brief)
    except ShotVideoError as exc:
        raise EstudioMediaQuoteError({**_BRIEF_INVALID, 'fields': exc.fields}) from None
    now = now or datetime.now(timezone.utc)
    generation_rates, infrastructure_rates = clips_only_table_rates(now=now)
    quote_id = None
    with c.transaction():
        try:
            job_id = _image_job(c, user, thread_id, parsed.imageOrder, now)
            asset_id = promote_generated_image(c, owner_id=str(user['id']), job_id=job_id)
        except ShotVideoError as exc:
            detail = _NOT_READY if exc.fields.get('imageOrder') == 'not_ready' else _BRIEF_INVALID
            raise EstudioMediaQuoteError({**detail, 'fields': exc.fields}) from None
        try:
            clips_only_ensure_plan_anchor(c, user=user, thread_id=thread_id)
        except ClipsOnlyCloudNotReadyError:
            raise EstudioMediaQuoteError(_CLOUD_NOT_READY) from None
        except ClipsOnlyPlanBootstrapError:
            raise EstudioMediaQuoteError(_QUOTE_FAILED) from None
        try:
            request_id, readiness, snapshots = clips_only_build_quote_inputs(
                c, user=user, thread_id=thread_id, asset_id=asset_id, aspect_ratio=parsed.aspectRatio,
                guidance=shot_guidance(parsed),
                compile_batch=partial(compile_clips_only_animation_batch, duration_seconds=parsed.durationSeconds,
                                      model=parsed.model),
                issue_request_id=issue_request_id, now=now, generation_rates=generation_rates,
                infrastructure_rates=infrastructure_rates)
        except (ClipsOnlyFrameResolverError, ClipsOnlyPlanAnchorError, ClipsOnlyInputGateError,
                ClipsOnlyDraftError, ClipsOnlyBindingError, ValueError):
            raise EstudioMediaQuoteError(_QUOTE_FAILED) from None
        if readiness.complete:
            try:
                quote_id = issue_clips_only_quote(c, user, request_id, readiness, snapshots)['quoteId']
            except (ClipsOnlyInputGateError, ValueError):
                raise EstudioMediaQuoteError(_QUOTE_FAILED) from None
    max_eur = _max_eur(readiness.max_total_usd) if readiness.complete else None
    return shot_card(thread_id, parsed, quote_id, max_eur)


# --- Herramienta de Uony ----------------------------------------------------------------------------------------
DECLARATION = {
    'name': TOOL_NAME,
    'description': (
        'Prepara el vídeo de UN plano del storyboard (4, 6 u 8 segundos; 8 por defecto) a partir de su imagen de partida, que ya tiene '
        'que estar creada y lista (consulta su número con get_estudio_progress). El servidor calcula el precio '
        'máximo y muestra una tarjeta «Para crear»; no crea ni gasta: solo el cliente lo crea al aprobarlo («Crear» o un sí en el chat). '
        'El producto se mantiene idéntico a la imagen; sin voces ni música añadida. action, camera y sound '
        'describen el plano; titleEs y summaryEs van en español.'),
    'parameters': {'type': 'OBJECT', 'properties': {
        'imageOrder': {'type': 'INTEGER', 'description': 'El número de la imagen de partida según get_estudio_progress.'},
        'action': {'type': 'STRING', 'description': 'Qué pasa en el plano, con movimiento sutil y realista. De 8 a 300 caracteres.'},
        'camera': {'type': 'STRING', 'description': 'El movimiento de cámara (por ejemplo, travelling lento hacia el producto). De 4 a 160 caracteres.'},
        'sound': {'type': 'STRING', 'description': 'Sonido ambiente o efectos, sin voces. De 3 a 160 caracteres.'},
        'aspectRatio': {'type': 'STRING', 'enum': ['16:9', '9:16'], 'description': 'La de su imagen de partida: 16:9 o 9:16.'},
        'durationSeconds': {'type': 'INTEGER', 'description': 'Segundos del plano: solo 4, 6 u 8 (por defecto 8, el máximo).'},
        'titleEs': {'type': 'STRING', 'description': 'En español: título corto de la tarjeta. De 3 a 80 caracteres.'},
        'summaryEs': {'type': 'STRING', 'description': 'En español: el plano en una frase. De 8 a 120 caracteres.'},
    }, 'required': ['imageOrder', 'action', 'camera', 'sound', 'aspectRatio', 'titleEs', 'summaryEs']},
}
_BRIEF_HELP = ('Corrige los campos indicados y vuelve a prepararlo. Motivos: too_long o too_short, longitud; '
               'missing, falta; not_allowed, campo o texto no admitido; invalid, formato o número no válido.')
_WRITTEN_ONLY = {'error': 'written_only', 'message': 'Los vídeos de los planos se preparan en el chat escrito.'}


def shot_reply(card: dict) -> str:
    scene = card['scenes'][0]['title']
    scene = scene if scene.endswith(('.', '!', '?', '…')) else scene + '.'
    price = card.get('maxEur')
    close = (f"Como máximo cuesta ≈ {price.replace('.', ',')} € y lo paga tu proyecto de Google. Si te encaja, "
             'dime «sí» o pulsa «Crear» en la tarjeta; si quieres cambiar algo, dímelo.') if price else (
             'Todavía no puedo darte su precio y, sin precio, no se puede crear. Pídemelo de nuevo en un rato.')
    return (f"Te propongo el vídeo de este plano a partir de su imagen: {scene} Dura {card['meta']['durationSec']} segundos, "
            f"{card['meta']['aspect']}. {close}")


@dataclass(frozen=True)
class ShotVideoOutcome:
    reply: str
    card: dict | None


class ShotVideoTools:
    """El plano de este turno, preparado en memoria. Cerrado hasta que el worker lo habilita."""

    def __init__(self, thread_id):
        self.thread_id = thread_id if isinstance(thread_id, str) and thread_id else None
        self.enabled = False
        self.prepared = None

    def enable(self, settings, user) -> None:
        self.enabled = str(user['id']) in getattr(settings, 'creative_upload_pilot_user_ids', ())

    @staticmethod
    def quote_request_id(request_id):
        return uuid5(NAMESPACE_URL, f'uonify:shot-video-quote:{request_id}')

    def call(self, args, *, written: bool) -> dict:
        if not written:
            return dict(_WRITTEN_ONLY)
        if not self.enabled:
            return dict(_PILOT_ONLY)
        if not self.thread_id or not thread_fits_card(estudio_clip_thread_id(self.thread_id)):
            return dict(_QUOTE_FAILED)
        try:
            brief = parse_shot_video_brief(args)
        except ShotVideoError as error:
            return _model_view({'error': 'brief_invalid', 'message': _BRIEF_HELP, 'fields': error.fields})
        card_thread = estudio_clip_thread_id(self.thread_id)
        unsafe = {field: 'not_allowed' for field in ('titleEs', 'summaryEs')
                  if not _card_safe(card_thread, getattr(brief, field))}
        if unsafe:
            return _model_view({'error': 'brief_invalid', 'message': _BRIEF_HELP, 'fields': unsafe})
        if self.prepared is not None and self.prepared != brief:
            return {'error': 'one_piece', 'message': 'Este mensaje ya tiene un plano preparado.'}
        self.prepared = brief
        return _model_view({'prepared': True, 'message': (
            'El vídeo del plano queda preparado. El servidor contestará al cliente con el plano y el precio máximo '
            'en la tarjeta «Para crear». No anuncies el precio ni digas que está creado.')})

    def commit(self, c, *, settings, user, request_id) -> ShotVideoOutcome | None:
        if self.prepared is None:
            return None
        try:
            with c.transaction():
                card = quote_estudio_shot_video(
                    c, settings=settings, user=user, thread_id=estudio_clip_thread_id(self.thread_id),
                    brief=self.prepared, issue_request_id=self.quote_request_id(request_id))
                card = project_estudio_card(card)
        except EstudioMediaQuoteError as error:
            logger.warning('Plano sin tarjeta: error=%s', error.detail['error'])
            return ShotVideoOutcome(error.detail['message'], None)
        except EstudioCardError:
            logger.warning('Plano sin tarjeta: error=card_unsafe')
            return ShotVideoOutcome(_QUOTE_FAILED['message'], None)
        return ShotVideoOutcome(shot_reply(card), card)
