"""Ajustes de la próxima pieza (boceto v3): se guardan por cuenta y mandan en la imagen y el vídeo desde texto."""
from contextlib import contextmanager
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import creative_estudio_next_piece as route
from app.creative_clips_only_text_direction import parse_text_video_brief


class _Result:
    def __init__(self, row):
        self.row = row

    def fetchone(self):
        return self.row


class _Conn:
    def __init__(self, store):
        self.store = store

    def execute(self, sql, params=()):
        text = ' '.join(sql.split())
        if text.startswith('CREATE TABLE'):
            return _Result(None)
        if text.startswith('SELECT settings'):
            return _Result({'settings': self.store['row']} if self.store.get('row') else None)
        if text.startswith('INSERT INTO creative_estudio_next_piece'):
            self.store['row'] = params[1]
            return _Result(None)
        raise AssertionError('SQL inesperada: ' + text)


class _Db:
    def __init__(self, store):
        self.store = store

    @contextmanager
    def connect(self):
        yield _Conn(self.store)


def _client(monkeypatch):
    store = {}
    monkeypatch.setattr(route, 'require_user', lambda c, r: {'id': 'u1'})
    monkeypatch.setattr(route, 'require_origin', lambda request, origin: None)
    app = FastAPI()
    app.include_router(route.routes(SimpleNamespace(origin='https://ai-dev.uonify.com'), _Db(store)))
    return TestClient(app), store


def test_por_defecto_y_guardado(monkeypatch):
    client, store = _client(monkeypatch)
    monkeypatch.setattr(route, 'video_durations', lambda quality: [4, 6, 8])
    import app.creative_estudio_estimate as estimate
    monkeypatch.setattr(estimate, 'next_piece_estimate_eur', lambda kind, quality, seconds: f'{kind}-{seconds}')
    assert client.get('/api/uony/estudio/next-piece').json() == {
        'kind': 'video', 'aspect': '16:9', 'quality': 'media', 'duration': 8, 'count': 1, 'durations': [4, 6, 8],
        'estimateEur': 'video-8'}
    saved = {'kind': 'image', 'aspect': '9:16', 'quality': 'alta', 'duration': 6, 'count': 3}
    view = {**saved, 'durations': [4, 6, 8], 'estimateEur': 'image-6'}
    assert client.put('/api/uony/estudio/next-piece', json=saved).json() == view
    assert client.get('/api/uony/estudio/next-piece').json() == view
    # Un modelo que no admita esos segundos lleva al máximo que sí admite.
    monkeypatch.setattr(route, 'video_durations', lambda quality: [4, 8])
    assert client.get('/api/uony/estudio/next-piece').json()['duration'] == 8
    assert client.put('/api/uony/estudio/next-piece', json={**saved, 'duration': 5}).status_code == 422
    assert client.put('/api/uony/estudio/next-piece', json={**saved, 'model': 'veo'}).status_code == 422
    assert client.put('/api/uony/estudio/next-piece', json={**saved, 'aspect': '4:3'}).status_code == 422
    assert client.put('/api/uony/estudio/next-piece', json={**saved, 'count': 5}).status_code == 422


def test_mandan_en_imagen_y_video_y_no_tocan_lo_demas():
    settings = route.NextPiece(kind='video', aspect='9:16', quality='baja', duration=4)
    kw = {'image_tool': 'prepare_image', 'video_tool': 'prepare_text_video', 'shot_tool': 'prepare_shot_video'}
    assert route.apply_next_piece('prepare_text_video', {'scene': 'x', 'quality': 'alta'}, settings, **kw) == {
        'scene': 'x', 'quality': 'baja', 'aspectRatio': '9:16', 'durationSeconds': 4}
    assert route.apply_next_piece('prepare_image', {'a': 1}, settings, **kw) == {
        'a': 1, 'quality': 'baja', 'aspectRatio': '9:16'}
    assert route.apply_next_piece('prepare_shot_video', {'a': 1}, settings, **kw) == {
        'a': 1, 'aspectRatio': '9:16', 'durationSeconds': 4}
    assert route.apply_next_piece('prepare_music', {'a': 1}, settings, **kw) == {'a': 1}
    assert route.apply_next_piece('prepare_image', {'a': 1}, None, **kw) == {'a': 1}


def test_el_video_desde_texto_admite_vertical():
    brief = parse_text_video_brief({
        'scene': 'A steel watch on a wet slate', 'action': 'The watch turns slowly on itself', 'camera': 'hold',
        'style': 'Warm cinematic light', 'sound': 'Soft ambient room tone', 'ending': 'The dial faces the camera',
        'titleEs': 'Reloj vertical', 'summaryEs': 'El reloj gira despacio', 'aspectRatio': '9:16'})
    assert brief.aspectRatio == '9:16'


def test_image_choice_blocks_text_video_only():
    image = route.NextPiece(kind='image')
    video = route.NextPiece(kind='video')
    assert route.kind_mismatch('prepare_text_video', image, video_tool='prepare_text_video')['error'] == 'next_piece_kind'
    assert route.kind_mismatch('prepare_image', image, video_tool='prepare_text_video') is None
    assert route.kind_mismatch('prepare_text_video', video, video_tool='prepare_text_video') is None
    assert route.kind_mismatch('prepare_text_video', None, video_tool='prepare_text_video') is None
