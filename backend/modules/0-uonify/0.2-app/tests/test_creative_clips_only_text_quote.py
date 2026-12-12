"""Cotización del vídeo desde texto: sin foto, manifiesto vacío, tarjeta card-safe y puerta del dinero intacta.

Sin PostgreSQL: `FakeConnection` reproduce en memoria SOLO las sentencias de ensure, ancla, persistencia y
aprobación de la cotización, y falla ante cualquier otra (en especial, ante `creative_owned_inputs`). Es red
interna: la prueba de verdad es la del dueño por la interfaz real.
"""

from contextlib import contextmanager
from copy import deepcopy
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import json
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest

from app import creative_price_table
from app.creative_clips_only_plan_bootstrap import (clips_only_ensure_plan_anchor,
                                                    estudio_clip_thread_id)
from app.creative_clips_only_pricing import clips_only_table_rates
from app.creative_clips_only_quote_orchestration import clips_only_build_text_quote_inputs
from app.creative_clips_only_text_direction import compile_clips_only_text_batch
from app.creative_clips_only_text_quote import (ClipsOnlyTextQuoteError,
                                                quote_clips_only_text_video)
from app.creative_composite_quote import canonical_sha256
from app.creative_estudio_agent_tools import _leak
from app.creative_execution_ledger import approve_composite_quote
from app.creative_planning import AUDITED_PROJECT
from app.creative_price_table import (PRICES, QUOTE_TTL, VEO_FAST, TablePrice,
                                      build_price_table, current_price_table, price_table_sha256)


USER_ID = '6f2c1d4e-8a3b-4c5d-9e0f-112233445566'
SUBJECT = 'google-subject-dueno'
USER = {'id': USER_ID, 'google_subject': SUBJECT}
THREAD = estudio_clip_thread_id('0b9d6c1a-2e3f-4a5b-8c7d-665544332211')
BRIEF = {
    'scene': 'A red fox in a snowy pine forest at dawn, wide shot at ground level',
    'action': 'The fox trots across the fresh snow, pauses and sniffs the air',
    'camera': 'follow',
    'style': 'Photorealistic, soft golden dawn light and cold blue shadows',
    'sound': 'Crunching snow, distant birds and a light breeze',
    'ending': 'The fox stops and looks straight at the camera',
    'titleEs': 'Zorro en la nieve',
    'summaryEs': 'Un zorro rojo cruza un bosque nevado al amanecer y se para a mirar a cámara.',
}
_QUOTE_COLUMNS = (
    'id', 'user_id', 'issue_request_id', 'plan_id', 'thread_id', 'uonify_project_id',
    'google_subject', 'google_project_id', 'plan_revision', 'source_plan_sha256',
    'execution_snapshot_sha256', 'edit_recipe_sha256', 'input_manifest_sha256',
    'request_group_sha256', 'limits_sha256', 'binding_sha256', 'costs_snapshot_sha256',
    'quote_sha256', 'source_plan_snapshot', 'execution_snapshot', 'edit_recipe',
    'input_manifest', 'limits_snapshot', 'quote_snapshot', 'max_total_usd', 'expires_at')


class _Result:
    def __init__(self, row=None):
        self._row = row

    def fetchone(self):
        return self._row


class FakeConnection:
    """PostgreSQL mínimo en memoria. `transaction()` hace de savepoint: si algo falla, deshace el estado."""

    def __init__(self, *, cloud=True, billing='enabled'):
        self.statements = []
        self.state = {'threads': [], 'plans': [], 'quotes': {}}
        self.approvals = []
        self.cloud = ({'user_id': USER_ID, 'google_subject': SUBJECT, 'project_id': AUDITED_PROJECT,
                       'status': 'connected', 'project_check': {'ready': True, 'billing': billing}}
                      if cloud else None)

    @contextmanager
    def transaction(self):
        saved = deepcopy(self.state)
        try:
            yield self
        except BaseException:
            self.state = saved
            raise

    def execute(self, sql, params=()):
        text = ' '.join(sql.split())
        self.statements.append(text)
        assert 'creative_owned_inputs' not in text, 'un vídeo sin foto no toca recursos propios'
        if 'pg_advisory_xact_lock' in text:
            return _Result({'pg_advisory_xact_lock': ''})
        if text.startswith('INSERT INTO uony_threads'):
            self.state['threads'].append((params[0], params[1]))
            return _Result()
        if text.startswith('INSERT INTO uony_creative_plans'):
            user_id, plan_id, subject, project, thread, _, product, revision, skill, recipe, plan = params
            row = {'id': str(plan_id), 'user_id': user_id, 'google_subject': subject,
                   'project_id': project, 'thread_id': thread, 'product_id': product,
                   'product_revision': revision, 'skill_version': skill, 'recipe': recipe,
                   'plan': plan.obj, 'status': 'draft', 'revision': 1}
            self.state['plans'].append(row)
            return _Result({'id': row['id']})
        if 'FROM uony_creative_plans p JOIN uony_threads t' in text:
            row = next((item for item in self.state['plans']
                        if item['user_id'] == params[0] and item['id'] == str(params[1])), None)
            return _Result(row and {**row, 'uonify_project_id': None, 'thread_deleted_at': None})
        if 'FROM uony_creative_plans' in text and text.endswith('LIMIT 1'):
            rows = [item for item in self.state['plans']
                    if item['user_id'] == params[0] and item['thread_id'] == params[1]]
            return _Result(rows[-1] if rows else None)
        if 'FROM google_cloud_connections' in text:
            return _Result(self.cloud)
        if text.startswith('SELECT * FROM users WHERE id=%s'):
            return _Result({'id': USER_ID, 'google_subject': SUBJECT, 'deletion_requested_at': None}
                           if params[0] == USER_ID else None)
        if text.startswith('SELECT * FROM creative_execution_quotes') and 'AND id=%s' in text:
            # La aprobación busca la cotización por su id (FOR SHARE).
            return _Result(next((row for (user, _), row in self.state['quotes'].items()
                                 if user == params[0] and str(row['id']) == str(params[1])), None))
        if text.startswith('SELECT * FROM creative_execution_quotes'):
            return _Result(self.state['quotes'].get((params[0], str(params[1]))))
        if text.startswith('INSERT INTO creative_execution_quotes'):
            key = (params[1], str(params[2]))
            if key in self.state['quotes']:
                return _Result()
            row = dict(zip(_QUOTE_COLUMNS, (getattr(value, 'obj', value) for value in params)))
            self.state['quotes'][key] = {**row, 'currency': 'USD'}
            return _Result(self.state['quotes'][key])
        if 'FROM creative_execution_approvals' in text:
            # La aprobación previa de la misma petición, o la que ya usó la cotización.
            column = 'request_id' if 'AND request_id=%s' in text else 'quote_id'
            found = next((row for row in self.approvals if row['user_id'] == params[0]
                          and str(row[column]) == str(params[1])), None)
            return _Result(found)
        if text.startswith('INSERT INTO creative_execution_approvals'):
            row = dict(zip(('id', 'user_id', 'quote_id', 'request_id', 'actor_id', 'quote_sha256',
                            'binding_sha256', 'costs_snapshot_sha256', 'max_total_usd',
                            'approved_at'), params))
            self.approvals.append(row)
            return _Result(row)
        raise AssertionError('SQL inesperada: ' + text)


def _settings(*, pilot=True):
    # Solo la lista piloto: las tarifas ya no son configuración (S4), salen de la tabla en código.
    return SimpleNamespace(creative_upload_pilot_user_ids=(USER_ID,) if pilot else ())


def _quote(c, now, **kwargs):
    settings = kwargs.pop('settings', None) or _settings()
    return quote_clips_only_text_video(c, settings=settings, user=USER, thread_id=THREAD,
                                       brief=kwargs.pop('brief', BRIEF), now=now, **kwargs)


def _other_table_version():
    """La tabla vigente con Veo 3.1 Fast a otro precio: lo que traería un despliegue con otra versión."""
    prices = tuple(TablePrice(item.key, Decimal('0.12'), item.unit, item.source, item.observed_at,
                              item.evidence, item.evidence_sha256) if item.key == VEO_FAST else item
                   for item in PRICES)
    table = current_price_table()
    return build_price_table(prices, table.craft, table.exchange, table.quote_ttl)


def test_the_8_second_text_video_with_veo_31_fast_is_priced_from_the_table_without_a_file():
    # S4: sin fichero de operador y sin reiniciar. La tabla vale aunque su observación tenga más de un día.
    observed = date.fromisoformat(current_price_table().price(VEO_FAST).observed_at)
    c, now = FakeConnection(), datetime.combine(observed + timedelta(days=3), datetime.min.time(), timezone.utc)
    assert now.date() - observed > timedelta(days=1)
    card = _quote(c, now)
    (row,) = c.state['quotes'].values()
    # 8 s × 0,10 $ de Veo 3.1 Fast + 0,02 $ de Storage y transferencia, con el cambio explícito de la tabla.
    assert card['maxEur'] == '0.82' and row['max_total_usd'] == Decimal('0.82')
    costs = row['quote_snapshot']['costs']
    assert {item['service']: item['maxUsd'] for item in costs} == {
        'google_veo': '0.80', 'google_cloud_storage': '0.01', 'google_transcoder': '0.00',
        'craft_render': '0.00', 'google_cloud_transfer': '0.01'}
    assert {item['priceTableSha256'] for item in costs} == {price_table_sha256()}
    (operation,) = row['quote_snapshot']['execution']['requestOperations']
    assert operation['model'] == 'veo-3.1-fast-generate-001'
    assert operation['requestSnapshot']['body']['parameters']['durationSeconds'] == 8
    # La cotización sigue caducando pronto: vale QUOTE_TTL desde que se hace.
    assert row['expires_at'] == now + QUOTE_TTL


def test_the_approval_revalidates_the_quote_against_the_current_price_table(monkeypatch):
    c, now = FakeConnection(), datetime.now(timezone.utc)
    _quote(c, now)
    (row,) = c.state['quotes'].values()

    def approve():
        return approve_composite_quote(
            c, USER, row['id'], uuid4(), quote_sha256=row['quote_sha256'],
            binding_sha256=row['binding_sha256'], costs_snapshot_sha256=row['costs_snapshot_sha256'],
            max_total_usd=str(row['max_total_usd']), acknowledged=True, now=now + timedelta(minutes=1))

    # Un despliegue trae otra versión de la tabla: la cotización hecha con la anterior ya no se aprueba.
    monkeypatch.setattr(creative_price_table, '_CURRENT', _other_table_version())
    with pytest.raises(ValueError, match='otra versión de la tabla'):
        approve()
    assert c.approvals == []
    # Con la versión con la que se cotizó, la misma aprobación pasa: el freno era solo la tabla.
    monkeypatch.undo()
    approval = approve()
    assert approval.quote_sha256 == row['quote_sha256'] and len(c.approvals) == 1


def test_the_quote_still_expires_and_the_approval_checks_it():
    c, now = FakeConnection(), datetime.now(timezone.utc)
    _quote(c, now)
    (row,) = c.state['quotes'].values()

    def approve(at):
        return approve_composite_quote(
            c, USER, row['id'], uuid4(), quote_sha256=row['quote_sha256'],
            binding_sha256=row['binding_sha256'], costs_snapshot_sha256=row['costs_snapshot_sha256'],
            max_total_usd=str(row['max_total_usd']), acknowledged=True, now=at)

    with pytest.raises(ValueError, match='cotización vigente'):
        approve(now + QUOTE_TTL)
    assert c.approvals == []
    assert approve(now + QUOTE_TTL - timedelta(seconds=1)).max_total_usd == '0.82'


def test_a_retry_of_crear_after_a_table_change_or_expiry_returns_the_existing_approval(monkeypatch):
    # REA (29-11, Q3): el reintento idempotente va antes de la tabla vigente y de la caducidad.
    c, now, request_id = FakeConnection(), datetime.now(timezone.utc), uuid4()
    _quote(c, now)
    (row,) = c.state['quotes'].values()

    def approve(request, at, **changes):
        fields = dict(quote_sha256=row['quote_sha256'], binding_sha256=row['binding_sha256'],
                      costs_snapshot_sha256=row['costs_snapshot_sha256'],
                      max_total_usd=str(row['max_total_usd']))
        fields.update(changes)
        return approve_composite_quote(c, USER, row['id'], request, acknowledged=True, now=at, **fields)

    first = approve(request_id, now + timedelta(minutes=1))
    assert len(c.approvals) == 1
    # Un despliegue cambia la tabla: el reintento de la misma petición devuelve la misma aprobación.
    monkeypatch.setattr(creative_price_table, '_CURRENT', _other_table_version())
    again = approve(request_id, now + timedelta(minutes=2))
    assert again == first and len(c.approvals) == 1
    # Y una aprobación nueva (otra petición) de esa cotización sigue sin pasar.
    with pytest.raises(ValueError, match='ya tiene una aprobación'):
        approve(uuid4(), now + timedelta(minutes=2))
    monkeypatch.undo()
    # Pasada la caducidad, el reintento también devuelve la misma aprobación.
    assert approve(request_id, now + QUOTE_TTL + timedelta(minutes=1)) == first and len(c.approvals) == 1
    # La coherencia de huellas se comprueba siempre, también en el reintento.
    with pytest.raises(ValueError, match='cotización vigente'):
        approve(request_id, now + timedelta(minutes=3), quote_sha256='0' * 64)


def test_text_quote_persists_once_with_an_empty_manifest():
    c, now, request_id = FakeConnection(), datetime.now(timezone.utc), uuid4()
    card = _quote(c, now, issue_request_id=request_id)
    (row,) = c.state['quotes'].values()
    assert UUID(card['quoteId']) and card['quoteId'] == str(row['id'])
    assert row['input_manifest'] == [] and row['input_manifest_sha256'] == canonical_sha256([])
    execution = row['quote_snapshot']['execution']
    (operation,) = execution['requestOperations']
    assert operation['kind'] == 'video_generation'
    assert operation['requestSnapshot']['inputManifest'] == []
    assert operation['requestSnapshot']['body']['parameters'] == {
        'sampleCount': 1, 'durationSeconds': 8, 'resolution': '720p', 'aspectRatio': '16:9',
        'generateAudio': True, 'personGeneration': 'allow_adult'}
    generation = [item for item in row['quote_snapshot']['costs'] if item['component'] == 'generation']
    assert [item['maxUsd'] for item in generation] == ['0.80']
    # Idempotente por issue_request_id: misma cotización, una sola fila.
    again = _quote(c, now, issue_request_id=request_id)
    assert again['quoteId'] == card['quoteId'] and len(c.state['quotes']) == 1
    assert len(c.state['plans']) == 1


def test_card_is_card_safe_and_carries_only_the_spanish_summary():
    c, now = FakeConnection(), datetime.now(timezone.utc)
    card = _quote(c, now)
    assert card['kind'] == 'plan' and card['threadId'] == THREAD
    assert card['title'] == BRIEF['titleEs']
    assert card['scenes'] == [{'index': 1, 'title': BRIEF['summaryEs'], 'subtitle': 'Calidad media'}]
    assert card['meta'] == {'format': 'Vídeo rápido', 'scenes': 1, 'durationSec': 8,
                            'aspect': '16:9', 'resolution': '720p',
                            'engineLabel': 'Vídeo con IA de Google'}
    assert card['payer'] == 'customer_google_project'
    assert _leak(card) is None
    text = json.dumps(card, ensure_ascii=False)
    for internal in ('USD', 'gs://', 'veo-', 'Veo', 'Any person shown', BRIEF['scene'], BRIEF['sound'],
                     AUDITED_PROJECT, SUBJECT):
        assert internal not in text


def test_a_price_table_that_does_not_validate_gives_no_price_and_writes_nothing(monkeypatch):
    # Defensa en profundidad: una tabla vigente con mala forma ya para el import (hallazgo M1). Si aun así la
    # tabla en uso no validara, no da precio: la cotización falla y el savepoint deshace también el DRAFT.
    table = current_price_table()
    monkeypatch.setattr(creative_price_table, '_CURRENT',
                        build_price_table((), table.craft, table.exchange, table.quote_ttl))
    c, now = FakeConnection(), datetime.now(timezone.utc)
    with pytest.raises(ClipsOnlyTextQuoteError) as caught:
        _quote(c, now)
    assert caught.value.detail['error'] == 'quote_failed'
    assert c.state == {'threads': [], 'plans': [], 'quotes': {}}
    assert not any(text.startswith('INSERT INTO creative_execution_quotes') for text in c.statements)


@pytest.mark.parametrize('kwargs, error, fields', [
    ({'settings': 'no-pilot'}, 'pilot_only', None),
    ({'thread_id': 'hilo-del-chat'}, 'quote_failed', None),
    ({'brief': {**BRIEF, 'summaryEs': 'Mira https://example.com'}}, 'brief_invalid', {'summaryEs': 'invalid'}),
    ({'brief': {**BRIEF, 'aspectRatio': '4:3'}}, 'brief_invalid', {'aspectRatio': 'invalid'}),
    # La clave que no es del esquema no se repite: cuenta como 'brief'.
    ({'brief': {**BRIEF, 'extra': 'campo'}}, 'brief_invalid', {'brief': 'not_allowed'}),
])
def test_gates_and_brief_are_checked_before_any_sql(kwargs, error, fields):
    c, now = FakeConnection(), datetime.now(timezone.utc)
    settings = _settings(pilot=False) if kwargs.get('settings') == 'no-pilot' else _settings()
    with pytest.raises(ClipsOnlyTextQuoteError) as caught:
        quote_clips_only_text_video(
            c, settings=settings, user=USER, thread_id=kwargs.get('thread_id', THREAD),
            brief=kwargs.get('brief', BRIEF), now=now)
    assert caught.value.detail['error'] == error
    # Solo brief_invalid dice al modelo qué campos fallan y por qué; los demás, solo error y mensaje.
    assert caught.value.detail.get('fields') == fields
    assert set(caught.value.detail) == ({'error', 'message'} | ({'fields'} if fields else set()))
    assert c.statements == []


def test_a_brief_with_minors_is_refused_before_any_sql_and_says_which_field():
    # Solo personas adultas (personGeneration='allow_adult'): la tarjeta no puede prometer un niño que Veo bloquea.
    c, now = FakeConnection(), datetime.now(timezone.utc)
    brief = {**BRIEF, 'scene': 'A girl walks her dog on a sunny beach',
             'summaryEs': 'Una niña pasea a su perro por la playa'}
    with pytest.raises(ClipsOnlyTextQuoteError) as caught:
        _quote(c, now, brief=brief)
    assert caught.value.detail == {'error': 'brief_invalid', 'message': 'No se pudo preparar ese vídeo.',
                                   'fields': {'scene': 'minors'}}
    assert c.statements == [] and c.state == {'threads': [], 'plans': [], 'quotes': {}}


def _ui_length(text):
    """Como `text.length` de JS, que es lo que mide estudioCard.ts: unidades UTF-16."""
    return len(text.encode('utf-16-le')) // 2


def test_the_scene_title_fits_the_interface_guard_even_with_an_emoji():
    # Hallazgo M1: estudioCard.ts exige text(scenes[i].title, 120) en unidades UTF-16 y, si una escena no
    # cabe, descarta la tarjeta entera sin avisar. Un emoji fuera del plano básico cuenta 2.
    c, now = FakeConnection(), datetime.now(timezone.utc)
    fits = '\U0001F98A ' + 'z' * 117                   # 119 puntos de código y 120 unidades UTF-16
    card = _quote(c, now, brief={**BRIEF, 'summaryEs': fits})
    assert card['scenes'] == [{'index': 1, 'title': fits, 'subtitle': 'Calidad media'}] and _ui_length(card['scenes'][0]['title']) == 120
    too_long = fits + 'z'                              # 120 puntos de código, que pydantic admite, y 121 unidades
    c = FakeConnection()
    with pytest.raises(ClipsOnlyTextQuoteError) as caught:
        _quote(c, now, brief={**BRIEF, 'summaryEs': too_long})
    assert caught.value.detail['fields'] == {'summaryEs': 'too_long'}
    assert c.statements == []


def test_cloud_not_ready_says_so_and_leaves_nothing_written():
    c, now = FakeConnection(cloud=False), datetime.now(timezone.utc)
    with pytest.raises(ClipsOnlyTextQuoteError) as caught:
        _quote(c, now)
    assert caught.value.detail == {'error': 'cloud_not_ready',
                                   'message': 'Conecta tu Google Cloud para crear el vídeo.'}
    assert c.state == {'threads': [], 'plans': [], 'quotes': {}}


def test_a_failure_after_the_first_writes_rolls_back_the_savepoint():
    # La conexión existe pero la facturación no está activa: ensure crea el DRAFT y la persistencia lo
    # rechaza al validar el pagador. El savepoint deshace también el DRAFT y el hilo.
    c, now = FakeConnection(billing='disabled'), datetime.now(timezone.utc)
    with pytest.raises(ClipsOnlyTextQuoteError) as caught:
        _quote(c, now)
    assert caught.value.detail['error'] == 'quote_failed'
    assert any(text.startswith('INSERT INTO uony_creative_plans') for text in c.statements)
    assert c.state == {'threads': [], 'plans': [], 'quotes': {}}


def _ready_plan(c):
    clips_only_ensure_plan_anchor(c, user=USER, thread_id=THREAD)
    return c


def test_orchestration_without_photo_binds_and_snapshots_the_empty_manifest():
    c, now = _ready_plan(FakeConnection()), datetime.now(timezone.utc)
    generation, infrastructure = clips_only_table_rates(now=now)
    _, readiness, snapshots = clips_only_build_text_quote_inputs(
        c, user=USER, thread_id=THREAD, brief=BRIEF,
        compile_batch=compile_clips_only_text_batch, issue_request_id=uuid4(), now=now,
        generation_rates=generation, infrastructure_rates=infrastructure)
    assert readiness.complete is True and readiness.components_usd['generation'] == '0.80'
    assert snapshots.input_manifest_json == '[]'
    quote = json.loads(readiness.quote_snapshot_json)
    assert quote['execution']['inputManifestSha256'] == canonical_sha256([])
    assert json.loads(snapshots.limits_snapshot_json) == {
        'schemaVersion': 1, 'maxDurationSeconds': 8, 'resolution': '720p'}
    assert readiness.approval_ready is False and readiness.execution_authorized is False


def test_orchestration_without_rates_is_incomplete():
    c, now = _ready_plan(FakeConnection()), datetime.now(timezone.utc)
    _, readiness, _ = clips_only_build_text_quote_inputs(
        c, user=USER, thread_id=THREAD, brief=BRIEF,
        compile_batch=compile_clips_only_text_batch, issue_request_id=uuid4(), now=now)
    assert readiness.complete is False and readiness.max_total_usd is None


def test_orchestration_rejects_a_director_that_returns_inputs():
    c, now = _ready_plan(FakeConnection()), datetime.now(timezone.utc)
    with_inputs = SimpleNamespace(batch=SimpleNamespace(
        requests=(SimpleNamespace(input_manifest=({'sha256': 'f' * 64},)),)))
    with pytest.raises(ValueError, match='no admite entradas'):
        clips_only_build_text_quote_inputs(
            c, user=USER, thread_id=THREAD, brief=BRIEF,
            compile_batch=lambda brief, *, project: with_inputs,
            issue_request_id=uuid4(), now=now)


def test_high_quality_text_video_uses_veo_31_and_says_so_on_the_card():
    """11-12: calidad alta = Veo 3.1 (0,40 $/s); la tarjeta dice «Vídeo de calidad» y nunca el modelo."""
    from app.creative_clips_only_text_direction import compile_clips_only_text_batch, text_video_model
    assert text_video_model('alta') == 'veo-3.1-generate-001'
    assert text_video_model('media') == text_video_model('baja') == 'veo-3.1-fast-generate-001'
    brief = {**BRIEF, 'quality': 'alta'}
    c = FakeConnection()
    card = quote_clips_only_text_video(c, settings=_settings(), user=USER, thread_id=THREAD, brief=brief)
    (row,) = c.state['quotes'].values()
    (operation,) = row['quote_snapshot']['execution']['requestOperations']
    assert operation['model'] == 'veo-3.1-generate-001'
    assert card['meta']['format'] == 'Vídeo de calidad' and card['scenes'][0]['subtitle'] == 'Calidad alta'


@pytest.mark.parametrize('seconds, veo_usd, total', [(4, '0.40', '0.42'), (6, '0.60', '0.62')])
def test_a_shorter_vertical_shot_is_priced_by_its_seconds(seconds, veo_usd, total):
    # 12-12 (dueño): cada plano dura 4, 6 u 8 s y puede ser vertical; la tarifa es por segundo.
    observed = date.fromisoformat(current_price_table().price(VEO_FAST).observed_at)
    c, now = FakeConnection(), datetime.combine(observed + timedelta(days=3), datetime.min.time(), timezone.utc)
    card = _quote(c, now, brief={**BRIEF, 'durationSeconds': seconds, 'aspectRatio': '9:16'})
    (row,) = c.state['quotes'].values()
    assert card['meta']['durationSec'] == seconds and card['meta']['aspect'] == '9:16'
    assert card['maxEur'] is not None and row['max_total_usd'] == Decimal(total)
    costs = {item['service']: item['maxUsd'] for item in row['quote_snapshot']['costs']}
    assert costs['google_veo'] == veo_usd
    (operation,) = row['quote_snapshot']['execution']['requestOperations']
    params = operation['requestSnapshot']['body']['parameters']
    assert params['durationSeconds'] == seconds and params['aspectRatio'] == '9:16'
