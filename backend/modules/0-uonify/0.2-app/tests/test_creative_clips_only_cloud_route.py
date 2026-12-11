"""La pieza se ve y se descarga desde el Google Cloud del cliente (11-12-2026)."""
from contextlib import contextmanager
from types import SimpleNamespace

from cryptography.fernet import Fernet
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import creative_clips_only_cloud_route as route
from app.creative_clips_only_drive_delivery_store import AdoptedClip
from app.creative_storage_contracts import StorageReceipt
from app.google_cloud_provider import SCOPE

KEY = Fernet.generate_key()
RECEIPT = StorageReceipt('cliente-bucket', 'uonify/a1/b2/c3.mp4', 17, 'video/mp4', 10, 'a' * 64)


class _Rows:
    def __init__(self, row):
        self.row = row

    def fetchone(self):
        return self.row


class _Conn:
    def execute(self, sql, params=()):
        return _Rows({'google_subject': 'g1', 'project_id': 'proyecto-cliente', 'status': 'connected',
                      'project_check': {'ready': True},
                      'refresh_encrypted': Fernet(KEY).encrypt(b'r').decode(), 'scope': SCOPE})


class _Db:
    @contextmanager
    def connect(self):
        yield _Conn()


class _Upstream:
    def __init__(self, status, headers):
        self.status_code, self.headers, self.closed = status, headers, False

    def iter_content(self, size):
        yield b'0123456789'[:int(self.headers.get('Content-Length', 10))]

    def close(self):
        self.closed = True


def _client(monkeypatch, delivered=None, upstream_status=200):
    monkeypatch.setattr(route, 'require_user', lambda c, r: {'id': 'u1', 'google_subject': 'g1'})
    monkeypatch.setattr(route, 'clips_only_resolve_adopted_clip',
                        lambda c, user_id, job_id: AdoptedClip(receipt=RECEIPT, asset_id='as1'))
    monkeypatch.setattr(route, 'clips_only_get_delivery', lambda c, user_id, job_id: (
        SimpleNamespace(delivered_file_id=delivered) if delivered else None))
    seen = {}

    def fake_get(url, params, headers, stream, timeout):
        seen.update(url=url, params=params, headers=headers)
        h = {'Content-Length': '4', 'Content-Range': 'bytes 0-3/10'} if 'Range' in headers else {'Content-Length': '10'}
        return _Upstream(206 if 'Range' in headers else upstream_status, h)

    monkeypatch.setattr(route.requests, 'get', fake_get)
    app = FastAPI()
    cloud = SimpleNamespace(refresh=lambda refresh: 'tok')
    app.include_router(route.routes(SimpleNamespace(encryption_key=KEY), _Db(), cloud))
    return TestClient(app), seen


def test_cloud_info_gives_folder_and_no_drive_yet(monkeypatch):
    client, _ = _client(monkeypatch)
    body = client.get('/api/uony/estudio/clips/job-1/cloud').json()
    assert body['mimeType'] == 'video/mp4'
    assert body['folderUrl'] == ('https://console.cloud.google.com/storage/browser/'
                                 'cliente-bucket/uonify/a1/b2?project=proyecto-cliente')
    assert body['driveFileId'] is None
    assert body['fileName'].endswith('.mp4')


def test_cloud_info_reports_drive_when_saved(monkeypatch):
    client, _ = _client(monkeypatch, delivered='drive-file-123')
    assert client.get('/api/uony/estudio/clips/job-1/cloud').json()['driveFileId'] == 'drive-file-123'


def test_media_streams_from_client_bucket_with_download_header(monkeypatch):
    client, seen = _client(monkeypatch)
    res = client.get('/api/uony/estudio/clips/job-1/media?download=1')
    assert res.status_code == 200 and res.content == b'0123456789'
    assert res.headers['content-disposition'].startswith('attachment;')
    assert seen['url'].endswith('/b/cliente-bucket/o/uonify%2Fa1%2Fb2%2Fc3.mp4')
    assert seen['params'] == {'alt': 'media', 'generation': '17'}
    assert seen['headers']['Authorization'] == 'Bearer tok'


def test_media_forwards_range_for_video_seek(monkeypatch):
    client, seen = _client(monkeypatch)
    res = client.get('/api/uony/estudio/clips/job-1/media', headers={'Range': 'bytes=0-3'})
    assert res.status_code == 206 and res.headers['content-range'] == 'bytes 0-3/10'
    assert res.headers['content-disposition'].startswith('inline;')
    assert seen['headers']['Range'] == 'bytes=0-3'


def test_media_asks_to_reconnect_when_google_refuses(monkeypatch):
    client, _ = _client(monkeypatch, upstream_status=403)
    res = client.get('/api/uony/estudio/clips/job-1/media')
    assert res.status_code == 409 and res.json()['detail']['error'] == 'cloud_not_ready'
