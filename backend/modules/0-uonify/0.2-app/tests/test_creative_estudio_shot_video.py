"""Vídeo de un plano del storyboard desde su imagen de partida generada (piloto automático, 10-12-2026).

La imagen adoptada se registra como input propio 'generated' (sin copia: ya vive en la ruta de assets del dueño)
y se cotiza con el mismo motor que «animar la foto». Fake de BD sobre el de la cotización del vídeo desde texto.
"""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app import creative_estudio_shot_video as shot
from app.creative_estudio_media import EstudioMediaQuoteError
from app.creative_storage_contracts import StorageReceipt

from tests.test_creative_clips_only_text_quote import THREAD, USER, USER_ID, FakeConnection, _Result, _settings

class _Rows:
    def __init__(self, rows):
        self.rows = rows

    def fetchall(self):
        return self.rows


SHA = 'c' * 64
JOB = '7b1f2a3c-4d5e-4f60-8a7b-9c0d1e2f3a4b'
IMAGE_ASSET = '1a2b3c4d-5e6f-4a7b-8c9d-0e1f2a3b4c5d'
RECEIPT = StorageReceipt('uonify-out-test', f'creative/users/{USER_ID}/assets/{IMAGE_ASSET}/{SHA}.png', 1234,
                         'image/png', 2048, SHA)
BRIEF = {'imageOrder': 1, 'action': 'A drop of water slides slowly down the watch crystal',
         'camera': 'Slow push-in towards the dial', 'sound': 'Soft water drops and a quiet tick',
         'aspectRatio': '16:9', 'titleEs': 'Plano 1 · la gota', 'summaryEs': 'Una gota resbala por el cristal del reloj.'}


class ShotConnection(FakeConnection):
    def __init__(self, *, image_kind='image_generation'):
        super().__init__()
        self.owned = {}
        self.image_row = {'id': uuid4(), 'expires_at': datetime.now(timezone.utc) + timedelta(hours=1),
                          'quote_snapshot': {'execution': {'requestOperations': [{'kind': image_kind}]}}}

    def execute(self, sql, params=()):
        text = ' '.join(sql.split())
        if 'FROM creative_execution_quotes WHERE user_id=%s AND thread_id=%s ORDER BY' in text:
            return _Rows([self.image_row])  # la más reciente primero; aquí, solo la imagen
        if text.startswith('SELECT id, kind, authorization_state FROM creative_owned_inputs'):
            return _Result(next((r for r in self.owned.values() if r['sha256'] == params[1]), None))
        if text.startswith('INSERT INTO creative_owned_inputs'):
            row = dict(zip(('user_id', 'id', 'uonify_project_id', 'sha256', 'kind', 'mime_type', 'byte_size',
                            'origin', 'storage_bucket', 'storage_name', 'storage_generation'), params))
            self.owned[row['id']] = {**row, 'authorization_state': 'allowed'}
            return _Result({'id': row['id']})
        if 'FROM creative_owned_inputs WHERE user_id=%s AND id=%s' in text:
            return _Result(self.owned.get(str(params[1])))
        if 'FROM creative_owned_inputs' in text and 'sha256' in text:
            return _Result(next((r for r in self.owned.values() if r['sha256'] == params[1]), None))
        return super().execute(sql, params)


@pytest.fixture(autouse=True)
def _image_ready(monkeypatch):
    monkeypatch.setattr(shot, 'quote_job_status', lambda c, user, row, now: {'status': 'ready', 'jobId': JOB})
    monkeypatch.setattr(shot, 'clips_only_resolve_adopted_clip',
                        lambda c, user_id, job_id: SimpleNamespace(receipt=RECEIPT, asset_id=IMAGE_ASSET))


def _quote(c, **kwargs):
    return shot.quote_estudio_shot_video(c, settings=kwargs.pop('settings', None) or _settings(), user=USER,
                                         thread_id=THREAD, brief=kwargs.pop('brief', BRIEF),
                                         now=datetime.now(timezone.utc), issue_request_id=uuid4(), **kwargs)


def test_a_ready_generated_image_becomes_an_owned_input_and_its_shot_is_quoted():
    c = ShotConnection()
    card = _quote(c)
    (owned,) = c.owned.values()
    assert owned['origin'] == 'generated' and owned['kind'] == 'image' and owned['storage_generation'] == 1234
    assert owned['id'] == shot.generated_image_asset_id(USER_ID, SHA)
    assert card['quoteId'] and card['meta']['format'] == 'Vídeo de un plano' and card['meta']['aspect'] == '16:9'
    (row,) = c.state['quotes'].values()
    (operation,) = row['quote_snapshot']['execution']['requestOperations']
    assert operation['requestSnapshot']['inputManifest'][0]['sha256'] == SHA
    _quote(c)                                           # idempotente: no registra la imagen dos veces
    assert len(c.owned) == 1


def test_the_chosen_veo_animates_the_image_and_shows_on_the_card():
    """12-12 (como Flow): con Veo 3.1 elegido, el plano desde su imagen sale con Veo 3.1 y cuesta más que Fast."""
    totals = {}
    for model, label in (('veo-3.1-generate-001', 'Veo 3.1'), (None, 'Auto (Uony)')):
        c = ShotConnection()
        card = _quote(c, brief={**BRIEF, **({'model': model} if model else {})})
        (row,) = c.state['quotes'].values()
        (operation,) = row['quote_snapshot']['execution']['requestOperations']
        assert operation['model'] == (model or 'veo-3.1-fast-generate-001')
        assert card['scenes'][0]['subtitle'] == label
        totals[label] = row['max_total_usd']
    assert totals['Veo 3.1'] > totals['Auto (Uony)']


def test_only_a_ready_image_can_start_a_shot(monkeypatch):
    with pytest.raises(EstudioMediaQuoteError) as error:
        _quote(ShotConnection(image_kind='music_generation'))
    assert error.value.detail['error'] == 'brief_invalid'
    monkeypatch.setattr(shot, 'quote_job_status', lambda c, user, row, now: {'status': 'quoted'})
    with pytest.raises(EstudioMediaQuoteError) as error:
        _quote(ShotConnection())
    assert error.value.detail['error'] == 'image_not_ready'
    with pytest.raises(EstudioMediaQuoteError):
        _quote(ShotConnection(), brief={**BRIEF, 'imageOrder': 5})


def test_the_tool_prepares_in_memory_and_the_turn_quotes_it():
    tools = shot.ShotVideoTools('0b9d6c1a-2e3f-4a5b-8c7d-665544332211')
    assert tools.call(BRIEF, written=True)['error'] == 'pilot_only'
    tools.enable(_settings(), USER)
    assert tools.call({**BRIEF, 'imageOrder': 0}, written=True)['fields'] == {'imageOrder': 'invalid'}
    assert tools.call(BRIEF, written=True)['prepared'] is True
    outcome = tools.commit(ShotConnection(), settings=_settings(), user=USER, request_id=uuid4())
    assert outcome.card['quoteId'] and outcome.reply.startswith('Te propongo el vídeo de este plano')
