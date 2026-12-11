"""Campana de avisos (boceto v3 de Estudio, 11-12-2026): avisos leídos del estado real de las piezas."""
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import uony_notifications_routes as route

NOW = datetime.now(timezone.utc)


class _Result:
    def __init__(self, rows):
        self.rows = rows

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows


class _Conn:
    def __init__(self, store):
        self.store = store

    def execute(self, sql, params=()):
        text = ' '.join(sql.split())
        if text.startswith('CREATE TABLE'):
            return _Result([])
        if text.startswith('INSERT INTO uony_notification_since'):
            self.store['since'].setdefault(params[0], params[1])
            return _Result([])
        if text.startswith('SELECT since FROM'):
            return _Result([{'since': self.store['since'][params[0]]}])
        if text.startswith('SELECT q.id'):
            return _Result([dict(row) for row in self.store['pieces']])
        if text.startswith('SELECT notification_id, read_at'):
            return _Result([{'notification_id': k, 'read_at': v} for k, v in self.store['reads'].items()])
        if text.startswith('INSERT INTO uony_notification_reads'):
            self.store['reads'].setdefault(params[1], params[2])
            return _Result([])
        raise AssertionError('SQL inesperada: ' + text)


class _Db:
    def __init__(self, store):
        self.store = store

    @contextmanager
    def connect(self):
        yield _Conn(self.store)


def _client(monkeypatch, pieces, since):
    store = {'pieces': pieces, 'reads': {}, 'since': {'u1': since}}
    monkeypatch.setattr(route, 'require_user', lambda c, r: {'id': 'u1'})
    monkeypatch.setattr(route, 'require_origin', lambda request, origin: None)
    monkeypatch.setattr(route, 'quote_job_status', lambda c, user, row, now: {'status': row['status']})
    app = FastAPI()
    app.include_router(route.routes(SimpleNamespace(origin='https://ai-dev.uonify.com'), _Db(store)))
    return TestClient(app), store


def _piece(qid, status, minutes_ago, kind='video_generation'):
    return {'id': qid, 'status': status, 'created_at': NOW - timedelta(minutes=minutes_ago), 'expires_at': NOW,
            'quote_snapshot': {'execution': {'requestOperations': [{'kind': kind}]}}}


def test_avisa_de_lo_terminado_y_no_de_lo_que_se_crea(monkeypatch):
    client, _ = _client(monkeypatch, [
        _piece('q1', 'ready', 5, 'image_generation'), _piece('q2', 'creating', 4), _piece('q3', 'stalled', 3),
    ], NOW - timedelta(hours=1))
    body = client.get('/api/notifications').json()
    assert [(i['title'], i['readAt']) for i in body['items']] == [
        ('Tu imagen está lista', None), ('Tu vídeo no terminó', None)]
    assert body['unread'] == 2 and body['items'][0]['href'] == '/espacio/estudio'
    assert body['items'][0]['type'] == 'video_ready'


def test_lo_terminado_antes_de_estrenar_la_campana_llega_leido(monkeypatch):
    client, _ = _client(monkeypatch, [_piece('q1', 'ready', 120)], NOW - timedelta(minutes=30))
    body = client.get('/api/notifications').json()
    assert body['unread'] == 0 and body['items'][0]['readAt']


def test_marcar_leido_uno_y_todos(monkeypatch):
    client, store = _client(monkeypatch, [_piece('q1', 'ready', 5), _piece('q2', 'failed', 4)], NOW - timedelta(hours=1))
    first = client.post('/api/notifications/estudio:q1:ready/read').json()
    assert first['id'] == 'estudio:q1:ready' and first['unread'] == 1
    assert client.post('/api/notifications/nada/read').status_code == 404
    assert client.post('/api/notifications/read-all').json()['updated'] == 1
    assert client.get('/api/notifications').json()['unread'] == 0
    assert set(store['reads']) == {'estudio:q1:ready', 'estudio:q2:failed'}
