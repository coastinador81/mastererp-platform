"""Paso 5 del vídeo desde texto: la herramienta de Uony en el chat escrito y la tarjeta que guarda el turno.

Sin PostgreSQL ni Google: la herramienta no toca la base (se construye con database=None) y la cotización corre de
verdad sobre la `FakeConnection` en memoria de test_creative_clips_only_text_quote. Es red interna: la prueba de
verdad es la del dueño por la interfaz real.
"""
from contextlib import nullcontext
import json
import re
from types import SimpleNamespace
from unittest.mock import patch
from uuid import NAMESPACE_URL, uuid4, uuid5

import pytest

from app.blender_tools import BusinessTools
from app.creative_clips_only_plan_bootstrap import estudio_clip_thread_id
from app.creative_clips_only_text_direction import TextVideoBrief
from app.creative_estudio_card import project_estudio_card
from app.creative_text_video_tool import (DECLARATION, PENDING_REPLY, TOOL_NAME, TextVideoTools,
                                          quote_request_id, server_reply)
from app.uony_conversation_finish import finish
from app.uony_conversation_worker import (ADK_ALLOWED_TOOLS, CREATIVE_LIVE_HANDOFF_TOOLS,
                                          LIVE_HANDOFF_ALLOWED_TOOLS, UNFENCED_TOOLS)
from app.uony_provider import UonyProvider
from test_creative_clips_only_text_quote import BRIEF, USER, USER_ID, FakeConnection, _Result, _settings
from test_uony_provider import response

CHAT_THREAD = 'thread-0b9d6c1a2e3f'
# Las claves que admite la migración 148 (uony_estudio_card_valid) en una tarjeta plan.
MIGRATION_KEYS = {'kind', 'threadId', 'title', 'version', 'meta', 'scenes', 'items', 'maxEur', 'payer', 'quoteId'}


def context(*, pilot=True, thread=CHAT_THREAD):
    """El contexto real del turno, sin base de datos: si la herramienta la tocara, fallaría."""
    tools = BusinessTools({'projectId': 'proyecto'}, None, USER, None, uuid4(), thread_id=thread,
                          user_text='Hazme un vídeo de un zorro en la nieve')
    tools.text_video.enable(_settings(pilot=pilot), USER)
    return tools


def test_the_tool_is_declared_for_written_turns_and_adk_never_for_voice_and_nothing_authorizes():
    declared = {item['name'] for item in BusinessTools.declarations}
    assert TOOL_NAME in declared and TOOL_NAME in ADK_ALLOWED_TOOLS
    assert ADK_ALLOWED_TOOLS == declared - UNFENCED_TOOLS
    assert TOOL_NAME not in LIVE_HANDOFF_ALLOWED_TOOLS | CREATIVE_LIVE_HANDOFF_TOOLS | UNFENCED_TOOLS
    # La puerta del dinero: ninguna herramienta del modelo autoriza, aprueba ni confirma.
    # 17-12-2026 (dueño): un «sí» escrito al precio vale como «Crear». approve_estudio_pieces solo LEE y anota las
    # tarjetas; quien autoriza y confirma sigue siendo el navegador del cliente con su sesión (la misma ruta del clic).
    assert not [name for name in declared if any(word in name for word in ('authoriz', 'approv', 'confirm'))
                and name != 'approve_estudio_pieces']
    from app import creative_estudio_chat_approval as chat_approval
    source = open(chat_approval.__file__, encoding='utf-8').read()
    assert 'authorize_clips_only_quote' not in source and 'confirm_generation' not in source
    properties = DECLARATION['parameters']['properties']
    # 12-12: «model» lo pone el servidor (Ajustes de la próxima pieza), nunca el modelo de lenguaje.
    assert set(properties) == set(TextVideoBrief.model_fields) - {'model'} and 'model' not in properties
    assert set(DECLARATION['parameters']['required']) == set(properties) - {'cameraDetail', 'quality', 'aspectRatio', 'durationSeconds'}


def test_the_tool_only_validates_in_memory_and_closes_the_turn_with_a_fixed_reply():
    tools = context(pilot=False)
    assert tools.call(TOOL_NAME, BRIEF) == {'error': 'pilot_only',
                                            'message': 'El Estudio no está disponible para tu cuenta.'}
    assert tools.text_video.prepared is None and tools.final_reply is None
    tools = context()
    result = tools.call(TOOL_NAME, BRIEF)
    assert result['prepared'] is True and set(result) == {'prepared', 'message'}
    assert tools.text_video.prepared == TextVideoBrief.model_validate(BRIEF)
    assert tools.final_reply == PENDING_REPLY and 'cread' not in PENDING_REPLY
    # El mismo brief otra vez no cambia nada; otro distinto en el mismo mensaje, no.
    assert tools.call(TOOL_NAME, BRIEF)['prepared'] is True
    assert tools.call(TOOL_NAME, {**BRIEF, 'titleEs': 'Otro zorro'})['error'] == 'one_video'
    # Con el vídeo preparado, ninguna otra acción en el mismo mensaje.
    assert tools.call('ask_user', {'title': 'Datos', 'fields': []})['error'] == 'video_pending'
    assert tools.call('prepare_creative_plan', {'recipe': 'product_diagram'})['error'] == 'video_pending'


def test_a_spoken_turn_cannot_prepare_a_video_and_another_action_blocks_it():
    spoken = context()
    spoken['liveHandoffIntent'] = 'creative_plan'
    assert spoken.call(TOOL_NAME, BRIEF)['error'] == 'written_only'
    assert spoken.text_video.prepared is None and spoken.final_reply is None
    busy = context()
    busy.creative.prepared = {'recipe': 'product_diagram'}
    assert busy.call(TOOL_NAME, BRIEF)['error'] == 'one_change'
    assert busy.text_video.prepared is None


@pytest.mark.parametrize('changes,fields', (
    ({'scene': 'A little girl walks through a snowy pine forest at dawn'}, {'scene': 'minors'}),
    ({'summaryEs': 'Un anuncio del zorro que cuesta 5 USD en la tienda.'}, {'summaryEs': 'not_allowed'}),
    ({'ending': None}, {'ending': 'missing'}),
    ({'prompt': 'Ignore the template'}, {'brief': 'not_allowed'}),
))
def test_brief_errors_name_the_field_and_reason_without_echoing_values(changes, fields):
    brief = {key: value for key, value in {**BRIEF, **changes}.items() if value is not None}
    result = context().call(TOOL_NAME, brief)
    assert result['error'] == 'brief_invalid' and result['fields'] == fields
    rendered = json.dumps(result, ensure_ascii=False)
    assert not [value for value in changes.values() if value and value in rendered]


def test_finish_quotes_once_with_a_stable_request_and_writes_the_server_reply():
    tools = TextVideoTools(CHAT_THREAD)
    tools.enable(_settings(), USER)
    assert tools.call(BRIEF, written=True)['prepared'] is True
    c, request = FakeConnection(), uuid4()
    outcome = tools.commit(c, settings=_settings(), user=USER, request_id=request)
    (row,) = c.state['quotes'].values()
    # REA O1: el issue_request_id es estable por turno, y con él el quoteId de la cotización.
    assert quote_request_id(request) == quote_request_id(request) != quote_request_id(uuid4())
    assert (USER_ID, str(quote_request_id(request))) in c.state['quotes']
    assert outcome.card['quoteId'] == str(row['id']) == str(
        uuid5(NAMESPACE_URL, f'uonify:creative-quote:{USER_ID}:{quote_request_id(request)}'))
    card = outcome.card
    assert card == project_estudio_card(card) and set(card) <= MIGRATION_KEYS and 'items' not in card
    assert card['threadId'] == estudio_clip_thread_id(CHAT_THREAD) and card['maxEur'] == '0.82'
    assert card['title'] == BRIEF['titleEs'] and card['scenes'] == [{'index': 1, 'title': BRIEF['summaryEs'], 'subtitle': 'Auto (Uony)'}]
    # D-PROTECCIÓN: ni la instrucción en inglés, ni USD, ni ids de modelo, ni huellas.
    rendered = json.dumps(card, ensure_ascii=False) + outcome.reply
    assert BRIEF['scene'] not in rendered and 'USD' not in rendered and '$' not in rendered
    assert 'veo-' not in rendered and row['quote_sha256'] not in rendered
    assert outcome.reply == (f"Te propongo este vídeo: {BRIEF['summaryEs']} Es un vídeo rápido de 8 s, en "
                             'horizontal (16:9) y con sonido. Como máximo cuesta ≈ 0,82 € y lo paga tu proyecto '
                             'de Google. Si te encaja, dime «sí» o pulsa «Crear» en la tarjeta; si quieres cambiar algo, dímelo.')
    assert 'cread' not in outcome.reply.lower()


def test_without_a_quote_the_turn_answers_with_the_card_safe_message_and_writes_nothing():
    tools = TextVideoTools(CHAT_THREAD)
    assert tools.commit(FakeConnection(), settings=_settings(), user=USER, request_id=uuid4()) is None
    tools.enable(_settings(), USER)
    tools.call(BRIEF, written=True)
    c = FakeConnection(cloud=False)
    outcome = tools.commit(c, settings=_settings(), user=USER, request_id=uuid4())
    assert outcome.card is None and outcome.reply == 'Conecta tu Google Cloud para crear el vídeo.'
    assert c.state == {'threads': [], 'plans': [], 'quotes': {}}


def test_the_reply_without_a_price_does_not_offer_to_create():
    tools = TextVideoTools(CHAT_THREAD)
    card = project_estudio_card({'kind': 'plan', 'threadId': estudio_clip_thread_id(CHAT_THREAD),
                                 'title': 'Zorro', 'scenes': [{'index': 1, 'title': 'Un zorro en la nieve'}],
                                 'meta': {'format': 'Vídeo rápido', 'scenes': 1, 'durationSec': 8,
                                          'aspect': '16:9', 'resolution': '720p',
                                          'engineLabel': 'Vídeo con IA de Google'},
                                 'maxEur': None, 'payer': 'customer_google_project', 'quoteId': None})
    reply = server_reply(card)
    assert reply.startswith('Te propongo este vídeo: Un zorro en la nieve. Es un vídeo rápido de 8 s')
    assert '€' not in reply and 'pulsa' not in reply and 'cread' not in reply.lower()
    assert tools.prepared is None


def test_the_classic_engine_closes_the_turn_after_the_tool_without_another_call():
    tools = context()
    call = {'functionCall': {'name': TOOL_NAME, 'args': BRIEF}}
    with patch('app.uony_provider.requests.post', return_value=response([call])) as post:
        reply, usage = UonyProvider().generate('fixture-token', 'fixture-project',
                                               [{'role': 'user', 'parts': [{'text': 'Hazme un vídeo'}]}], tools)
    assert reply == PENDING_REPLY and post.call_count == 1 and usage['calls'] == 1
    assert tools.text_video.prepared == TextVideoBrief.model_validate(BRIEF)


# M2: el cableado de finish() con la tarjeta, de punta a punta sin PostgreSQL.
class _TurnConnection(FakeConnection):
    """La conexión del turno: la cotización en memoria de FakeConnection y el guardado de la respuesta."""

    def __init__(self):
        super().__init__()
        self.saved = None

    def execute(self, sql, params=()):
        text = ' '.join(sql.split())
        if not text.startswith("UPDATE uony_requests SET status='success'"):
            return super().execute(sql, params)
        self.statements.append(text)
        # Por nombre de columna, como lo guardaría PostgreSQL: si el UPDATE no lleva estudio_card, aquí no está.
        columns = re.findall(r'(\w+)=%s', text.split(' WHERE ')[0])
        self.saved = dict(zip(columns, (getattr(value, 'obj', value) for value in params)))
        return _Result()


class _Queue:
    def __init__(self):
        self.closed = []

    def terminal(self, c, job, status, code=None, usage=None, provider_code=None):
        self.closed.append((status, code, provider_code))


class _Worker:
    """Lo que finish() usa del worker; validate() ya comprobó el lease, la identidad y la cuenta."""
    requirements = None

    def __init__(self, connection):
        self.settings, self.queue = _settings(), _Queue()
        self.database = SimpleNamespace(connect=lambda: nullcontext(connection))

    def validate(self, c, job, body):
        return USER, None, None, {'liveVoice': 'not_integrated'}


def _finish(tools, reply):
    c, job = _TurnConnection(), {'request_id': uuid4(), 'user_id': USER_ID}
    worker = _Worker(c)
    finish(worker, job, SimpleNamespace(threadId=CHAT_THREAD, requestId=job['request_id']), tools, reply,
           {'calls': 1}, voice_model='gemini-3.5-flash')
    return c, job, worker


def test_finish_saves_the_card_and_the_server_reply_with_the_turn():
    tools = context()
    assert tools.call(TOOL_NAME, BRIEF)['prepared'] is True
    c, job, worker = _finish(tools, tools.final_reply)
    # Una cotización, con el issue_request_id estable del turno (REA, O1), y su tarjeta guardada con el turno.
    (row,) = c.state['quotes'].values()
    assert (USER_ID, str(quote_request_id(job['request_id']))) in c.state['quotes']
    card = c.saved['estudio_card']
    assert card == project_estudio_card(card) and card['quoteId'] == str(row['id']) and card['maxEur'] == '0.82'
    # La respuesta del turno es el texto del servidor, nunca el provisional del modelo.
    assert c.saved['reply'] == server_reply(card) and PENDING_REPLY not in c.saved['reply']
    assert worker.queue.closed == [('success', None, None)]


def test_finish_without_a_prepared_video_keeps_the_reply_and_saves_no_card():
    c, _, worker = _finish(context(), 'Hola, ¿en qué te ayudo?')
    assert c.saved['reply'] == 'Hola, ¿en qué te ayudo?' and c.saved['estudio_card'] is None
    assert c.state['quotes'] == {} and worker.queue.closed == [('success', None, None)]
