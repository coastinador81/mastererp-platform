"""Cotización del vídeo desde texto: sin foto, manifiesto vacío, tarjeta card-safe y puerta del dinero intacta.

Sin PostgreSQL: `FakeConnection` reproduce en memoria SOLO las sentencias de ensure, ancla y persistencia de la
cotización, y falla ante cualquier otra (en especial, ante `creative_owned_inputs`). Es red interna: la
prueba de verdad es la del dueño por la interfaz real.
"""

from contextlib import contextmanager
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from decimal import ROUND_CEILING, Decimal
import json
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest

from app.creative_clips_only_plan_bootstrap import (clips_only_ensure_plan_anchor,
                                                    estudio_clip_thread_id)
from app.creative_clips_only_quote_orchestration import clips_only_build_text_quote_inputs
from app.creative_clips_only_rate_snapshots import clips_only_operator_rate_snapshots
from app.creative_clips_only_text_direction import compile_clips_only_text_batch
from app.creative_clips_only_text_quote import (ClipsOnlyTextQuoteError,
                                                quote_clips_only_text_video)
from app.creative_composite_quote import canonical_sha256
from app.creative_estudio_agent_tools import _leak
from app.creative_planning import AUDITED_PROJECT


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
        if text.startswith('SELECT * FROM creative_execution_quotes'):
            return _Result(self.state['quotes'].get((params[0], str(params[1]))))
        if text.startswith('INSERT INTO creative_execution_quotes'):
            key = (params[1], str(params[2]))
            if key in self.state['quotes']:
                return _Result()
            row = dict(zip(_QUOTE_COLUMNS, (getattr(value, 'obj', value) for value in params)))
            self.state['quotes'][key] = {**row, 'currency': 'USD'}
            return _Result(self.state['quotes'][key])
        raise AssertionError('SQL inesperada: ' + text)


def _rate_config(now):
    image = {'gemini-nano-banana-2.1': '0.5', 'gemini-3.1-flash-image': '0.5',
             'gemini-3-pro-image': '2'}
    return {
        'checkedAt': (now - timedelta(minutes=5)).isoformat(),
        'expiresAt': (now + timedelta(hours=20)).isoformat(),
        'generation': {
            'imageInputPerMillionUsd': image, 'imageTextOutputPerMillionUsd': image,
            'image1kOutputUsd': image, 'imageInputTokens': {key: 1290 for key in image},
            'veoAudio720pPerSecondUsd': {'veo-3.1-fast-generate-001': '0.10',
                                         'veo-3.1-generate-001': '0.40'},
            'omniInputPerMillionUsd': '1', 'omniTextOutputPerMillionUsd': '1',
            'omniVideoOutputPerMillionUsd': '17.5', 'omniImageInputTokens': 258,
            'omniVideoInputTokensPerSecond': 258,
            'omniVideoOutputTokensPerSecond': {'360p': 1931, '720p': 5792, '1080p': 8688,
                                               '4k': 17376},
            'lyria30sClipUsd': '0.04', 'ttsInputPerMillionUsd': '0.5',
            'ttsOutputPerMillionUsd': '10', 'chirpPerMillionCharactersUsd': '30',
            'pricingEvidenceSha256': 'a' * 64, 'ttsEvidenceSha256': 'b' * 64},
        'infrastructure': {
            'location': 'us-central1', 'storageGibMonthUsd': '0.02', 'classAPer1000Usd': '0.005',
            'classBPer1000Usd': '0.0004', 'transferGibUsd': '0.12', 'transcoderHdMinuteUsd': '0.03',
            'storageEvidenceSha256': 'c' * 64, 'transcoderEvidenceSha256': 'd' * 64,
            'craftEvidenceSha256': 'e' * 64}}


def _settings(now, *, rates=True, pilot=True):
    return SimpleNamespace(
        creative_upload_pilot_user_ids=(USER_ID,) if pilot else (),
        creative_clips_only_rate_snapshots=_rate_config(now) if rates else None)


def _quote(c, now, **kwargs):
    settings = kwargs.pop('settings', None) or _settings(now)
    return quote_clips_only_text_video(c, settings=settings, user=USER, thread_id=THREAD,
                                       brief=kwargs.pop('brief', BRIEF), now=now, **kwargs)


def test_text_quote_with_rates_persists_once_with_an_empty_manifest():
    c, now, request_id = FakeConnection(), datetime.now(timezone.utc), uuid4()
    card = _quote(c, now, issue_request_id=request_id)
    (row,) = c.state['quotes'].values()
    assert UUID(card['quoteId']) and card['quoteId'] == str(row['id'])
    # El € es el de la ruta de la foto: el máximo en USD con cambio 1,00 y redondeo al alza.
    assert card['maxEur'] == str(Decimal(str(row['max_total_usd'])).quantize(
        Decimal('0.01'), rounding=ROUND_CEILING))
    assert Decimal(card['maxEur']) >= Decimal('0.80')
    assert row['input_manifest'] == [] and row['input_manifest_sha256'] == canonical_sha256([])
    execution = row['quote_snapshot']['execution']
    (operation,) = execution['requestOperations']
    assert operation['kind'] == 'video_generation'
    assert operation['requestSnapshot']['inputManifest'] == []
    assert operation['requestSnapshot']['body']['parameters'] == {
        'sampleCount': 1, 'durationSeconds': 8, 'resolution': '720p', 'aspectRatio': '16:9',
        'generateAudio': True, 'personGeneration': 'disallow'}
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
    assert card['scenes'] == [{'index': 1, 'title': BRIEF['summaryEs']}]
    assert card['meta'] == {'format': 'Vídeo rápido', 'scenes': 1, 'durationSec': 8,
                            'aspect': '16:9', 'resolution': '720p',
                            'engineLabel': 'Vídeo con IA de Google'}
    assert card['payer'] == 'customer_google_project'
    assert _leak(card) is None
    text = json.dumps(card, ensure_ascii=False)
    for internal in ('USD', 'gs://', 'veo-', 'Veo', 'No people', BRIEF['scene'], BRIEF['sound'],
                     AUDITED_PROJECT, SUBJECT):
        assert internal not in text


def test_without_rates_there_is_no_price_and_no_quote_is_persisted():
    c, now = FakeConnection(), datetime.now(timezone.utc)
    card = _quote(c, now, settings=_settings(now, rates=False))
    assert card['maxEur'] is None and card['quoteId'] is None
    assert c.state['quotes'] == {}
    assert not any(text.startswith('INSERT INTO creative_execution_quotes') for text in c.statements)


def test_stale_rates_degrade_to_no_price_without_touching_the_24h_gates():
    c, now = FakeConnection(), datetime.now(timezone.utc)
    settings = _settings(now - timedelta(days=2))   # captura de hace dos días: los gates de 24 h la rechazan
    card = _quote(c, now, settings=settings)
    assert card['maxEur'] is None and card['quoteId'] is None and c.state['quotes'] == {}


@pytest.mark.parametrize('kwargs, error, fields', [
    ({'settings': 'no-pilot'}, 'pilot_only', None),
    ({'thread_id': 'hilo-del-chat'}, 'quote_failed', None),
    ({'brief': {**BRIEF, 'summaryEs': 'Mira https://example.com'}}, 'brief_invalid', {'summaryEs': 'invalid'}),
    ({'brief': {**BRIEF, 'aspectRatio': '9:16'}}, 'brief_invalid', {'aspectRatio': 'invalid'}),
    # La clave que no es del esquema no se repite: cuenta como 'brief'.
    ({'brief': {**BRIEF, 'extra': 'campo'}}, 'brief_invalid', {'brief': 'not_allowed'}),
])
def test_gates_and_brief_are_checked_before_any_sql(kwargs, error, fields):
    c, now = FakeConnection(), datetime.now(timezone.utc)
    settings = _settings(now, pilot=False) if kwargs.get('settings') == 'no-pilot' else _settings(now)
    with pytest.raises(ClipsOnlyTextQuoteError) as caught:
        quote_clips_only_text_video(
            c, settings=settings, user=USER, thread_id=kwargs.get('thread_id', THREAD),
            brief=kwargs.get('brief', BRIEF), now=now)
    assert caught.value.detail['error'] == error
    # Solo brief_invalid dice al modelo qué campos fallan y por qué; los demás, solo error y mensaje.
    assert caught.value.detail.get('fields') == fields
    assert set(caught.value.detail) == ({'error', 'message'} | ({'fields'} if fields else set()))
    assert c.statements == []


def test_a_brief_with_people_is_refused_before_any_sql_and_says_which_field():
    # Hallazgo M2: la plantilla prohíbe personas y la petición va con personGeneration='disallow'.
    # Antes se cotizaba con precio y la tarjeta prometía una mujer que la instrucción niega.
    c, now = FakeConnection(), datetime.now(timezone.utc)
    brief = {**BRIEF, 'scene': 'A woman walks her dog on a sunny beach',
             'summaryEs': 'Una mujer pasea a su perro por la playa'}
    with pytest.raises(ClipsOnlyTextQuoteError) as caught:
        _quote(c, now, brief=brief)
    assert caught.value.detail == {'error': 'brief_invalid', 'message': 'No se pudo preparar ese vídeo.',
                                   'fields': {'scene': 'people'}}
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
    assert card['scenes'] == [{'index': 1, 'title': fits}] and _ui_length(card['scenes'][0]['title']) == 120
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
    generation, infrastructure = clips_only_operator_rate_snapshots(_settings(now), now=now)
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
