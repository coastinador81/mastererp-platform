"""Imagen del Estudio (Nano Banana, paso 1 del 10-12-2026): cotización, tarjeta y piezas del worker.

Cotiza con la tabla de precios en código, persiste una sola operación `image_generation` sin entradas, sale una
tarjeta card-safe que cabe en la 148, y el worker reconstruye región, límites y binding de la imagen sin tocar
los del clip. Reutiliza el PostgreSQL en memoria de la cotización del vídeo desde texto.
"""
from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from app.creative_clips_only_context_loader import ClipsOnlyContextError, _assert_body_matches_limits
from app.creative_clips_only_reader import (ClipsOnlyReaderError, _limits_from_snapshot,
                                            _location_from_endpoint)
from app.creative_estudio_agent_tools import _leak
from app.creative_estudio_image import (EstudioImageError, EstudioImageQuoteError,
                                        compile_estudio_text_image, quote_estudio_text_image)
from app.creative_execution_ledger import approve_composite_quote
from app.creative_google_generation_authority import GoogleGenerationAuthority, GoogleGenerationFence
from app.creative_google_provider_request import bind_google_provider_request
from app.creative_media_limits import image_limits
from app.creative_planning import AUDITED_PROJECT
from app.creative_request_fingerprint import fingerprint
from app.creative_estudio_image import image_model

from tests.test_creative_clips_only_text_quote import THREAD, USER, FakeConnection, _settings

BRIEF = {
    'subject': 'A steel automatic wristwatch with a black dial and a leather strap',
    'setting': 'On a dark slate surface with a few drops of water',
    'composition': 'Close-up three-quarter view, the watch centered and sharp',
    'lighting': 'Soft studio light with a thin warm rim light',
    'style': 'Premium product photography, neutral colors, realistic reflections',
    'aspectRatio': '4:5',
    'titleEs': 'Reloj sobre pizarra',
    'summaryEs': 'El reloj sobre pizarra oscura con gotas de agua y luz de estudio.',
}


def _quote(c, now=None, **kwargs):
    return quote_estudio_text_image(c, settings=kwargs.pop('settings', None) or _settings(), user=USER,
                                    thread_id=kwargs.pop('thread_id', THREAD), brief=kwargs.pop('brief', BRIEF),
                                    now=now or datetime.now(timezone.utc), **kwargs)


def test_one_nano_banana_image_is_priced_from_the_table_and_persisted_once():
    c, request_id, now = FakeConnection(), uuid4(), datetime.now(timezone.utc)
    card = _quote(c, now, issue_request_id=request_id)
    (row,) = c.state['quotes'].values()
    assert UUID(card['quoteId']) and card['quoteId'] == str(row['id'])
    # 1 imagen 1K de Nano Banana 2.1 (texto de salida acotado incluido) + Storage y transferencia: céntimos.
    assert Decimal('0') < row['max_total_usd'] <= Decimal('0.15')
    (operation,) = row['quote_snapshot']['execution']['requestOperations']
    assert operation['kind'] == 'image_generation'
    assert operation['model'] == image_model()
    assert operation['requestSnapshot']['inputManifest'] == []
    config = operation['requestSnapshot']['body']['generationConfig']['imageConfig']
    assert config == {'aspectRatio': '4:5', 'imageSize': '1K'}
    assert row['limits_snapshot'] == image_limits('4:5').payload()
    again = _quote(c, now, issue_request_id=request_id)
    assert again['quoteId'] == card['quoteId'] and len(c.state['quotes']) == 1


def test_the_image_quote_is_approved_by_the_same_money_gate_as_the_clip():
    c, now = FakeConnection(), datetime.now(timezone.utc)
    _quote(c, now)
    (row,) = c.state['quotes'].values()
    approval = approve_composite_quote(
        c, USER, row['id'], uuid4(), quote_sha256=row['quote_sha256'], binding_sha256=row['binding_sha256'],
        costs_snapshot_sha256=row['costs_snapshot_sha256'], max_total_usd=str(row['max_total_usd']),
        acknowledged=True, now=now)
    assert approval.quote_sha256 == row['quote_sha256'] and len(c.approvals) == 1


def test_the_card_is_card_safe_and_spanish():
    card = _quote(FakeConnection())
    assert card['kind'] == 'plan' and card['title'] == BRIEF['titleEs']
    assert card['meta'] == {'format': 'Imagen', 'scenes': 1, 'aspect': '4:5', 'resolution': '1K',
                            'engineLabel': 'Imagen con IA de Google'}
    assert card['scenes'] == [{'index': 1, 'title': BRIEF['summaryEs'], 'subtitle': 'Auto (Uony)'}]
    assert card['items'] == [{'index': 1, 'title': 'Imagen', 'state': 'enCola'}]
    assert not _leak(card)
    assert 'wristwatch' not in str(card)        # la instrucción en inglés no sale del servidor


@pytest.mark.parametrize('change,field', [
    ({'aspectRatio': '21:9'}, 'aspectRatio'),
    ({'titleEs': 'x' * 81}, 'titleEs'),
    ({'extra': 'no'}, 'brief'),
])
def test_a_bad_brief_is_refused_before_any_sql_and_names_the_field(change, field):
    c = FakeConnection()
    with pytest.raises(EstudioImageQuoteError) as error:
        _quote(c, brief={**BRIEF, **change})
    assert error.value.detail['error'] == 'brief_invalid' and field in error.value.detail['fields']
    assert c.statements == []


def test_pilot_and_thread_gates_come_first():
    c = FakeConnection()
    with pytest.raises(EstudioImageQuoteError) as error:
        _quote(c, settings=_settings(pilot=False))
    assert error.value.detail['error'] == 'pilot_only'
    with pytest.raises(EstudioImageQuoteError):
        _quote(c, thread_id='not-a-studio-thread')
    assert c.statements == []


def test_the_project_must_be_the_audited_one():
    with pytest.raises(EstudioImageError):
        compile_estudio_text_image(BRIEF, project='otro-proyecto')


# --- Piezas del worker -------------------------------------------------------------------------------------

def _authority(request, *, location='global'):
    return GoogleGenerationAuthority(
        owner_user_id='11111111-1111-4111-8111-111111111111', uonify_project_id=None,
        google_project=AUDITED_PROJECT, google_location=location, model=request.model,
        job_id='55555555-5555-4555-8555-555555555555', source_step_id='77777777-7777-4777-8777-777777777777',
        operation_id='44444444-4444-4444-8444-444444444444', request_sha256=fingerprint(request).sha256,
        approval_id='88888888-8888-4888-8888-888888888888', quote_sha256='b' * 64, binding_sha256='c' * 64,
        costs_snapshot_sha256='d' * 64, admission_sha256='e' * 64, claim_set_sha256='f' * 64,
        execution_graph_sha256='0' * 64)


FENCE = GoogleGenerationFence(attempt_id='22222222-2222-4222-8222-222222222222', attempt_no=1,
                              claim_lease_token='99999999-9999-4999-8999-999999999999', fence_epoch=1)


def test_the_worker_binds_the_image_request_to_its_global_endpoint_and_approved_limits():
    request = compile_estudio_text_image(BRIEF, project=AUDITED_PROJECT).request
    binding = bind_google_provider_request(request, 'uonify-out-test', _authority(request), FENCE)
    assert binding.snapshot['model'] == request.model
    with pytest.raises(ValueError):
        bind_google_provider_request(request, 'uonify-out-test', _authority(request, location='us-central1'),
                                     FENCE)
    assert _location_from_endpoint(request.endpoint, request) == 'global'
    limits = _limits_from_snapshot(image_limits('4:5').payload(), request)
    _assert_body_matches_limits(request, limits)
    with pytest.raises(ClipsOnlyContextError):
        _assert_body_matches_limits(request, image_limits('1:1'))
    with pytest.raises(ClipsOnlyReaderError):
        _limits_from_snapshot({'maxDurationSeconds': 8, 'resolution': '720p', 'schemaVersion': 1}, request)


# --- Herramienta de Uony (prepare_image) --------------------------------------------------------------------

from app.creative_text_image_tool import TextImageTools, server_reply  # noqa: E402

CHAT_THREAD = '0b9d6c1a-2e3f-4a5b-8c7d-665544332211'


def _tools(pilot=True):
    tools = TextImageTools(CHAT_THREAD)
    tools.enable(_settings(pilot=pilot), USER)
    return tools


def test_the_tool_only_prepares_in_memory_and_the_turn_quotes_it():
    tools = _tools()
    assert tools.call(BRIEF, written=True)['prepared'] is True
    assert tools.call({**BRIEF, 'titleEs': 'Otra'}, written=True)['error'] == 'one_image'
    c = FakeConnection()
    outcome = tools.commit(c, settings=_settings(), user=USER, request_id=uuid4())
    assert outcome.card['meta']['format'] == 'Imagen' and outcome.card['quoteId']
    assert outcome.reply.startswith('Te propongo esta imagen:') and 'pulsa «Crear»' in outcome.reply
    assert 'creada' not in outcome.reply.replace('no digas', '')


def test_the_tool_is_closed_outside_the_pilot_and_in_voice():
    assert _tools(pilot=False).call(BRIEF, written=True)['error'] == 'pilot_only'
    assert _tools().call(BRIEF, written=False)['error'] == 'written_only'


def test_a_bad_brief_returns_fields_without_values():
    result = _tools().call({**BRIEF, 'aspectRatio': '2:1'}, written=True)
    assert result['error'] == 'brief_invalid' and result['fields'] == {'aspectRatio': 'invalid'}


def test_the_reply_without_price_never_offers_to_create():
    card = {'meta': {'aspect': '1:1', 'resolution': '1K'}, 'scenes': [{'title': 'Un reloj'}], 'maxEur': None}
    assert 'no se puede crear' in server_reply(card)


def test_each_image_quality_model_is_quoted_with_its_own_price_row(monkeypatch):
    """11-12: Nano Banana 3 (alta) y Nano Banana 2 Lite (baja) cobran con SUS filas, no con las de la base."""
    import app.creative_estudio_image as module
    totals = {}
    for model in ('gemini-nano-banana-3', 'gemini-nano-banana-2.1', 'gemini-3.1-flash-lite-image'):
        monkeypatch.setattr(module, 'image_model', lambda quality='media', model=model: model)
        c = FakeConnection()
        _quote(c)
        (row,) = c.state['quotes'].values()
        (operation,) = row['quote_snapshot']['execution']['requestOperations']
        assert operation['model'] == model
        totals[model] = row['max_total_usd']
    assert totals['gemini-nano-banana-3'] == totals['gemini-nano-banana-2.1']   # mismas cifras en la página
    assert Decimal('0') < totals['gemini-3.1-flash-lite-image'] < totals['gemini-nano-banana-2.1']


@pytest.mark.parametrize('quality,label', [('alta', 'Auto (Uony)'), ('media', 'Auto (Uony)'), ('baja', 'Auto (Uony)')])
def test_the_client_quality_picks_the_model_and_shows_on_the_card(monkeypatch, quality, label):
    """11-12: la calidad legada elige el modelo; 12-12: sin modelo elegido la tarjeta dice «Auto (Uony)»."""
    import app.creative_estudio_image as module
    models = {'alta': 'gemini-nano-banana-3', 'media': 'gemini-nano-banana-2.1', 'baja': 'gemini-3.1-flash-lite-image'}
    monkeypatch.setattr(module, 'image_model', lambda q='media': models[q])
    c = FakeConnection()
    card = _quote(c, brief={**BRIEF, 'quality': quality})
    (row,) = c.state['quotes'].values()
    (operation,) = row['quote_snapshot']['execution']['requestOperations']
    assert operation['model'] == models[quality]
    assert card['scenes'][0]['subtitle'] == label
    assert 'nano' not in str(card).lower() and 'gemini' not in str(card).lower()


def test_an_unknown_quality_is_refused():
    with pytest.raises(Exception):
        compile_estudio_text_image({**BRIEF, 'quality': 'maxima'}, project=AUDITED_PROJECT)


def test_elements_enter_as_named_references_in_the_prompt():
    from app.creative_image_references import ImageGcsReference
    refs = tuple(ImageGcsReference(f'gs://cliente-bucket/x/{n}.jpg', 'image/jpeg', 100, f'{n:064x}', n) for n in (1, 2))
    directed = compile_estudio_text_image(
        {**BRIEF, 'elements': ['@KheledAutomatic']}, project=AUDITED_PROJECT, references=refs,
        reference_notes=('Reference images 1-2: product "KheledAutomatic".',))
    prompt = str(directed.request.body)
    assert 'Reference images 1-2: product "KheledAutomatic".' in prompt
    assert 'exactly like its reference images' in prompt
    assert len(directed.request.input_manifest) == 2


def test_elements_without_photos_are_refused():
    with pytest.raises(EstudioImageError):
        compile_estudio_text_image({**BRIEF, 'elements': ['@Nadie']}, project=AUDITED_PROJECT)


def test_the_worker_binds_an_image_with_element_references_like_flow():
    from dataclasses import replace
    from app.creative_image_references import ImageGcsReference
    refs = tuple(ImageGcsReference(f'gs://cliente-bucket/x/{n}.jpg', 'image/jpeg', 100, f'{n:064x}', n) for n in (1, 2, 3))
    request = compile_estudio_text_image(
        {**BRIEF, 'elements': ['@KheledAutomatic']}, project=AUDITED_PROJECT, references=refs,
        reference_notes=('Reference images 1-3: product "KheledAutomatic".',)).request
    binding = bind_google_provider_request(request, 'uonify-out-test', _authority(request), FENCE)
    assert binding.snapshot['model'] == request.model
    # Un cuerpo cuyas fotos no son las del manifiesto no se despacha.
    parts = request.body['contents'][0]['parts']
    swapped = {**request.body, 'contents': [{'role': 'user', 'parts': [parts[1], parts[0], *parts[2:]]}]}
    forged = replace(request, body=swapped)
    with pytest.raises(ValueError):
        bind_google_provider_request(forged, 'uonify-out-test', _authority(forged), FENCE)
