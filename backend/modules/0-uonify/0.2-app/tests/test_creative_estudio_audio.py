"""Voz en off (Chirp 3 HD) y música (Lyria 3 Clip) del Estudio, paso 2 del 10-12-2026.

Cotización con la tabla de precios en código y una sola operación por pieza, tarjetas card-safe, piezas del worker
(región, límites, binding) y la cadena staging → adopción del MP3 contra el Cloud Storage simulado de la imagen.
"""
from datetime import datetime, timezone
from decimal import Decimal
from hashlib import sha256
from uuid import UUID, uuid4

import pytest

from app.creative_audio_tools import MusicTools, VoiceoverTools, music_reply, voice_reply
from app.creative_cloud_tts_contracts import CloudTtsOutput
from app.creative_clips_only_context_loader import ClipsOnlyContextError, _assert_body_matches_limits
from app.creative_clips_only_reader import _limits_from_snapshot, _location_from_endpoint
from app.creative_estudio_agent_tools import _leak
from app.creative_estudio_audio import (EstudioAudioError, compile_estudio_music, compile_estudio_voiceover,
                                        quote_estudio_music, quote_estudio_voiceover)
from app.creative_estudio_media import EstudioMediaQuoteError
from app.creative_google_generation_authority import GoogleGenerationAuthority
from app.creative_google_provider_request import bind_google_provider_request
from app.creative_google_transport import GoogleDispatchResult
from app.creative_inline_media_adoption import adopt_inline_output
from app.creative_inline_media_staging import stage_inline_outputs
from app.creative_media_limits import music_limits, voice_limits
from app.creative_planning import AUDITED_PROJECT

from tests.test_creative_clips_only_text_quote import THREAD, USER, FakeConnection, _settings
from tests.test_creative_estudio_image_quote import FENCE, _authority as _worker_authority
from tests import test_creative_estudio_image_storage as storage

VOICE = {
    'script': 'Kheled Automatic. Acero, cristal de zafiro y un movimiento que no necesita pilas. Hecho para durar.',
    'voice': 'Charon',
    'titleEs': 'Voz del anuncio del reloj',
    'summaryEs': 'La narración del anuncio del Kheled Automatic con voz grave.',
}
MUSIC = {
    'mood': 'Elegant and confident',
    'genre': 'Cinematic minimal electronic',
    'instruments': 'Soft piano, warm synth pads, subtle pulse',
    'tempo': 'Medium, about 100 bpm',
    'use': 'Background for a premium wristwatch product video',
    'titleEs': 'Música del anuncio',
    'summaryEs': 'Un fondo elegante y moderno para el vídeo del reloj.',
}


def _quote(fn, brief, c, now=None, **kwargs):
    return fn(c, settings=kwargs.pop('settings', None) or _settings(), user=USER,
              thread_id=kwargs.pop('thread_id', THREAD), brief=brief, now=now or datetime.now(timezone.utc),
              **kwargs)


def test_a_voiceover_is_priced_by_characters_and_persisted_once():
    c, request_id, now = FakeConnection(), uuid4(), datetime.now(timezone.utc)
    card = _quote(quote_estudio_voiceover, VOICE, c, now, issue_request_id=request_id)
    (row,) = c.state['quotes'].values()
    assert UUID(card['quoteId']) and card['quoteId'] == str(row['id'])
    # ~100 caracteres a 30 $/M + Storage: muy por debajo de un céntimo de generación.
    assert Decimal('0') < row['max_total_usd'] <= Decimal('0.05')
    (operation,) = row['quote_snapshot']['execution']['requestOperations']
    assert operation['kind'] == 'voice_generation' and operation['model'] == 'chirp-3-hd'
    assert operation['requestSnapshot']['body']['voice'] == {'languageCode': 'es-ES',
                                                             'name': 'es-ES-Chirp3-HD-Charon'}
    assert row['limits_snapshot'] == voice_limits('Charon').payload()
    again = _quote(quote_estudio_voiceover, VOICE, c, now, issue_request_id=request_id)
    assert again['quoteId'] == card['quoteId'] and len(c.state['quotes']) == 1


def test_a_music_clip_is_priced_from_the_table_and_persisted_once():
    c, now = FakeConnection(), datetime.now(timezone.utc)
    card = _quote(quote_estudio_music, MUSIC, c, now)
    (row,) = c.state['quotes'].values()
    assert card['quoteId'] == str(row['id'])
    assert Decimal('0.04') <= row['max_total_usd'] <= Decimal('0.10')
    (operation,) = row['quote_snapshot']['execution']['requestOperations']
    assert operation['kind'] == 'music_generation'
    assert operation['requestSnapshot']['body']['store'] is False
    assert row['limits_snapshot'] == music_limits().payload()


def test_the_cards_are_card_safe_and_keep_the_english_prompt_on_the_server():
    voice = _quote(quote_estudio_voiceover, VOICE, FakeConnection())
    assert voice['meta'] == {'format': 'Voz en off', 'scenes': 1, 'engineLabel': 'Audio con IA de Google'}
    assert voice['scenes'] == [{'index': 1, 'title': VOICE['summaryEs'], 'subtitle': 'Voz de hombre, grave'}]
    music = _quote(quote_estudio_music, MUSIC, FakeConnection())
    assert music['meta'] == {'format': 'Música', 'scenes': 1, 'durationSec': 30,
                             'engineLabel': 'Audio con IA de Google'}
    assert not _leak(voice) and not _leak(music)
    assert 'piano' not in str(music) and 'Chirp' not in str(voice)


@pytest.mark.parametrize('fn,brief,change,field', [
    (quote_estudio_voiceover, VOICE, {'voice': 'Zephyr'}, 'voice'),
    (quote_estudio_voiceover, VOICE, {'script': 'ñ' * 2600}, 'script'),   # > 5.000 bytes UTF-8
    (quote_estudio_music, MUSIC, {'tempo': ''}, 'tempo'),
    (quote_estudio_music, MUSIC, {'lyrics': 'la la'}, 'brief'),
])
def test_a_bad_brief_is_refused_before_any_sql_and_names_the_field(fn, brief, change, field):
    c = FakeConnection()
    with pytest.raises(EstudioMediaQuoteError) as error:
        _quote(fn, {**brief, **change}, c)
    assert error.value.detail['error'] == 'brief_invalid' and field in error.value.detail['fields']
    assert c.statements == []


def test_pilot_gate_comes_first_and_the_project_must_be_the_audited_one():
    c = FakeConnection()
    with pytest.raises(EstudioMediaQuoteError) as error:
        _quote(quote_estudio_music, MUSIC, c, settings=_settings(pilot=False))
    assert error.value.detail['error'] == 'pilot_only' and c.statements == []
    with pytest.raises(EstudioAudioError):
        compile_estudio_voiceover(VOICE, project='otro-proyecto')
    with pytest.raises(EstudioAudioError):
        compile_estudio_music(MUSIC, project='otro-proyecto')


def test_the_music_prompt_forbids_vocals_and_real_artists():
    request = compile_estudio_music(MUSIC, project=AUDITED_PROJECT).request
    prompt = request.body['input'][0]['text']
    assert 'no vocals' in prompt and 'real artist' in prompt and 'Soft piano' in prompt


# --- Piezas del worker -------------------------------------------------------------------------------------

def test_the_worker_binds_voice_and_music_to_global_and_their_approved_limits():
    voice = compile_estudio_voiceover(VOICE, project=AUDITED_PROJECT).request
    music = compile_estudio_music(MUSIC, project=AUDITED_PROJECT).request
    for request, limits in ((voice, voice_limits('Charon')), (music, music_limits())):
        binding = bind_google_provider_request(request, 'uonify-out-test', _worker_authority(request), FENCE)
        assert binding.snapshot['model'] == request.model
        assert _location_from_endpoint(request.endpoint, request) == 'global'
        _assert_body_matches_limits(request, _limits_from_snapshot(limits.payload(), request))
    with pytest.raises(ClipsOnlyContextError):
        _assert_body_matches_limits(voice, voice_limits('Kore'))
    with pytest.raises(ClipsOnlyContextError):
        _assert_body_matches_limits(music, voice_limits('Kore'))


# --- Herramientas de Uony ----------------------------------------------------------------------------------

CHAT_THREAD = '0b9d6c1a-2e3f-4a5b-8c7d-665544332211'


def _tools(cls, pilot=True):
    tools = cls(CHAT_THREAD)
    tools.enable(_settings(pilot=pilot), USER)
    return tools


@pytest.mark.parametrize('cls,brief,start', [(VoiceoverTools, VOICE, 'Te propongo esta voz en off:'),
                                             (MusicTools, MUSIC, 'Te propongo esta música:')])
def test_the_tools_only_prepare_in_memory_and_the_turn_quotes_them(cls, brief, start):
    tools = _tools(cls)
    assert tools.call(brief, written=True)['prepared'] is True
    assert tools.call({**brief, 'titleEs': 'Otra cosa'}, written=True)['error'] == 'one_piece'
    outcome = tools.commit(FakeConnection(), settings=_settings(), user=USER, request_id=uuid4())
    assert outcome.card['quoteId'] and outcome.reply.startswith(start) and 'pulsa «Crear»' in outcome.reply
    assert _tools(cls, pilot=False).call(brief, written=True)['error'] == 'pilot_only'
    assert _tools(cls).call(brief, written=False)['error'] == 'written_only'


def test_the_replies_without_price_never_offer_to_create():
    card = {'meta': {'durationSec': 30}, 'scenes': [{'title': 'Un fondo', 'subtitle': 'Voz'}], 'maxEur': None}
    assert 'no se puede crear' in voice_reply(card) and 'no se puede crear' in music_reply(card)


def test_one_piece_per_message_across_video_image_voice_and_music():
    from app import blender_tools
    pieces = blender_tools.ESTUDIO_PIECES
    assert set(pieces) == {'prepare_text_video', 'prepare_image', 'prepare_voiceover', 'prepare_music', 'prepare_shot_video',
                           'prepare_montage'}
    names = {item['name'] for item in (blender_tools.VOICE_DECLARATION, blender_tools.MUSIC_DECLARATION)}
    assert names == {'prepare_voiceover', 'prepare_music'}


# --- Staging → adopción del MP3 -----------------------------------------------------------------------------

def _mp3(frames=20):
    frame = bytes.fromhex('fffb9064') + b'\x00' * 413          # MPEG-1 Layer III, 128 kbps, 44,1 kHz: 417 B
    return frame * frames


def test_a_voiceover_goes_from_generation_staging_to_its_canonical_audio_asset():
    data = _mp3()
    digest = sha256(data).hexdigest()
    output = CloudTtsOutput('audio/mpeg', data, digest, 44100, 2, 20 * 1152 / 44100)
    result = GoogleDispatchResult(
        storage.ATTEMPT, storage.REQUEST_SHA, 'completed', None, (output,),
        {'attemptId': storage.ATTEMPT, 'requestSha256': storage.REQUEST_SHA, 'provider': 'google_cloud_tts',
         'state': 'completed', 'providerOperation': None, 'outputSha256': [digest], 'usage': None})
    authority = GoogleGenerationAuthority(**{**storage._authority().__dict__, 'model': 'chirp-3-hd'})
    gcs, journal = storage.FakeGCS(), storage.FakeJournal()
    receipts = stage_inline_outputs(journal, authority=authority, fence=storage._fence(), result=result,
                                    output_prefix=storage.PREFIX, preflight_receipt=storage._preflight(),
                                    token='tok', session=gcs)
    assert receipts[0].name.endswith(f'/outputs/0000/0000/{digest}.mp3')
    assert [event[0] for event in journal.events] == ['handoff_ready']

    adopt_journal = storage.FakeJournal()
    ctx = storage._ctx().__class__(**{**storage._ctx().__dict__, 'model': 'chirp-3-hd'})
    adopt_authority = GoogleGenerationAuthority(**{
        **storage._authority('aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa').__dict__, 'model': 'chirp-3-hd'})
    outcome = adopt_inline_output(adopt_journal, adopt_authority, storage._fence(storage.ADOPT_ATTEMPT), ctx, gcs,
                                  storage._outcome)
    assert outcome.state == 'adopted', outcome.reasons
    assert outcome.storage_receipt.name == f'creative/users/{storage.OWNER}/assets/{storage.ASSET}/{digest}.mp3'
    succeeded = adopt_journal.events[-1]
    assert succeeded[0] == 'succeeded' and succeeded[4].kind == 'audio'
    assert succeeded[4].mime_type == 'audio/mpeg'


# --- Piloto automático: lectura de las piezas del hilo ------------------------------------------------------

from contextlib import contextmanager  # noqa: E402

from app import creative_estudio_progress_tool as progress  # noqa: E402


class _Rows:
    def __init__(self, rows):
        self.rows = rows

    def fetchall(self):
        return self.rows


class _ProgressDB:
    def __init__(self, rows):
        self.rows, self.queries = rows, []

    @contextmanager
    def connect(self):
        db = self

        class _C:
            def execute(self, sql, params):
                db.queries.append((sql, params))
                return _Rows(db.rows)
        yield _C()


def test_progress_lists_the_pieces_in_order_with_spanish_states_and_no_internals(monkeypatch):
    rows = [  # el más reciente primero, como lo devuelve la consulta
        {'id': 'q2', 'expires_at': None, 'quote_snapshot': {'execution': {'requestOperations': [
            {'kind': 'music_generation', 'model': 'lyria-3-clip-preview'}]}}},
        {'id': 'q1', 'expires_at': None, 'quote_snapshot': {'execution': {'requestOperations': [
            {'kind': 'image_generation', 'model': 'x'}]}}},
    ]
    states = {'q1': 'ready', 'q2': 'quoted'}
    monkeypatch.setattr(progress, 'quote_job_status', lambda c, user, row, now: {'status': states[row['id']]})
    db = _ProgressDB(rows)
    tools = progress.EstudioProgressTools(db, USER, CHAT_THREAD)
    assert tools.call({})['error'] == 'not_available'
    tools.enable(_settings(), USER)
    result = tools.call({})
    assert result == {'count': 2, 'pieces': [
        {'order': 1, 'kind': 'imagen', 'state': 'lista y guardada en su Drive'},
        {'order': 2, 'kind': 'música', 'state': 'esperando su aprobación (un sí en el chat o «Crear»)'}]}
    assert db.queries[0][1][1] == f'estudio-clip:{CHAT_THREAD}' or db.queries[0][1][1].endswith(CHAT_THREAD)
    assert 'lyria' not in str(result) and 'q1' not in str(result)
    assert tools.call({'x': 1})['error'] == 'invalid_tool'
