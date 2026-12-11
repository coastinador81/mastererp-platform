"""La pieza se ve y se descarga desde el Google Cloud del cliente (11-12-2026)."""
from contextlib import contextmanager
from types import SimpleNamespace

from cryptography.fernet import Fernet
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import creative_clips_only_cloud_route as route
from app import creative_estudio_cloud_files as route_files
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


def _no_filing(*args, **kwargs):
    raise route_files.CloudFilesError('sin red en la prueba')


def _client(monkeypatch, delivered=None, upstream_status=200, filing=_no_filing):
    monkeypatch.setattr(route, 'ensure_organized_copy', filing)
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


def _filed(calls):
    def filing(http, token, receipt, *, job_id, role, title):
        calls.append({'token': token, 'job': job_id, 'title': title, 'receipt': receipt})
        return 'video/animacion-kheledautomatic-atardecer_2026-12-11.mp4'
    return filing


def test_cloud_info_opens_the_type_folder_with_a_readable_name(monkeypatch):
    calls = []
    client, _ = _client(monkeypatch, filing=_filed(calls))
    body = client.get('/api/uony/estudio/clips/job-1/cloud',
                      params={'title': 'Animación @KheledAutomatic atardecer'}).json()
    assert body['folderUrl'] == ('https://console.cloud.google.com/storage/browser/'
                                 'cliente-bucket/video?project=proyecto-cliente')
    assert body['fileName'] == 'animacion-kheledautomatic-atardecer_2026-12-11.mp4'
    assert calls[0]['title'] == 'Animación @KheledAutomatic atardecer' and calls[0]['token'] == 'tok'


def test_the_filing_is_done_once_per_piece(monkeypatch):
    calls = []
    client, _ = _client(monkeypatch, filing=_filed(calls))
    client.get('/api/uony/estudio/clips/job-1/cloud')
    client.get('/api/uony/estudio/clips/job-1/cloud')
    assert len(calls) == 1


def test_download_uses_the_readable_name(monkeypatch):
    client, _ = _client(monkeypatch, filing=_filed([]))
    res = client.get('/api/uony/estudio/clips/job-1/media?download=1')
    assert res.headers['content-disposition'] == (
        'attachment; filename="animacion-kheledautomatic-atardecer_2026-12-11.mp4"')


QUOTE = '9a0e1c42-1111-4222-8333-444455556666'
ASSET = '7b1d2e33-1111-4222-8333-444455556666'


class _PieceConn:
    def __init__(self, store):
        self.store = store

    def execute(self, sql, params=()):
        text = ' '.join(sql.split())
        self.store['sql'].append(text)
        if 'FROM creative_execution_quotes' in text:
            return _Rows({'id': QUOTE, 'expires_at': None, 'quote_snapshot': {}} if params[1] == QUOTE else None)
        if 'FROM creative_assets WHERE' in text:
            return _Rows({'current_revision': 3})
        if 'SELECT r.role' in text:
            return _Rows({'role': 'generated_video'})
        if text.startswith('INSERT INTO creative_estudio_hidden_pieces'):
            self.store['hidden'].add(params[1])
            return _Rows(None)
        if 'SELECT quote_id FROM creative_estudio_hidden_pieces' in text:
            return _RowsAll([{'quote_id': q} for q in sorted(self.store['hidden'])])
        if text.startswith('CREATE TABLE'):
            return _Rows(None)
        return _Conn().execute(sql, params)


class _RowsAll(_Rows):
    def fetchall(self):
        return self.row


class _PieceDb:
    def __init__(self):
        self.store = {'sql': [], 'hidden': set()}

    @contextmanager
    def connect(self):
        yield _PieceConn(self.store)


def _piece_client(monkeypatch, status='ready', adopted=True):
    db = _PieceDb()
    calls = {'revoked': [], 'deleted': []}
    monkeypatch.setattr(route, 'require_user', lambda c, r: {'id': 'u1', 'google_subject': 'g1'})
    monkeypatch.setattr(route, 'require_origin', lambda request, origin: None)
    monkeypatch.setattr(route, 'quote_job_status', lambda c, user, row, now: {
        'quoteId': QUOTE, 'status': status, 'jobId': 'job-1'})

    def resolve(c, user_id, job_id):
        if not adopted:
            raise route.ClipsOnlyDriveDeliveryStoreError('sin pieza')
        return AdoptedClip(receipt=RECEIPT, asset_id=ASSET)

    monkeypatch.setattr(route, 'clips_only_resolve_adopted_clip', resolve)
    monkeypatch.setattr(route, 'revoke_creative_asset', lambda c, user, asset_id, *, expected_revision, reason:
                        calls['revoked'].append((str(asset_id), expected_revision)) or True)
    monkeypatch.setattr(route, 'delete_piece_files', lambda http, token, receipt, *, job_id, role:
                        calls['deleted'].append((token, receipt.name, job_id, role)) or 2)
    app = FastAPI()
    app.include_router(route.routes(SimpleNamespace(encryption_key=KEY, origin='https://x'), db,
                                    SimpleNamespace(refresh=lambda refresh: 'tok')))
    return TestClient(app), db, calls


def test_deleting_a_piece_hides_it_revokes_it_and_removes_its_files(monkeypatch):
    client, db, calls = _piece_client(monkeypatch)
    res = client.delete(f'/api/uony/estudio/pieces/{QUOTE}')
    assert res.status_code == 200
    assert res.json() == {'quoteId': QUOTE, 'deleted': True, 'cloudFilesDeleted': 2}
    assert calls['revoked'] == [(ASSET, 3)]
    assert calls['deleted'] == [('tok', RECEIPT.name, 'job-1', 'generated_video')]
    assert client.get('/api/uony/estudio/pieces/hidden').json() == {'quoteIds': [QUOTE]}


def test_a_piece_that_never_got_saved_is_only_hidden(monkeypatch):
    client, db, calls = _piece_client(monkeypatch, status='generated_delivery_failed', adopted=False)
    assert client.delete(f'/api/uony/estudio/pieces/{QUOTE}').json()['cloudFilesDeleted'] == 0
    assert not calls['revoked'] and not calls['deleted'] and db.store['hidden'] == {QUOTE}


def test_a_piece_being_created_is_not_deleted(monkeypatch):
    client, db, calls = _piece_client(monkeypatch, status='creating')
    res = client.delete(f'/api/uony/estudio/pieces/{QUOTE}')
    assert res.status_code == 409 and res.json()['detail']['error'] == 'piece_busy'
    assert not db.store['hidden'] and not calls['revoked']


def test_someone_elses_piece_is_not_found(monkeypatch):
    client, db, calls = _piece_client(monkeypatch)
    res = client.delete('/api/uony/estudio/pieces/11111111-2222-4333-8444-555555555555')
    assert res.status_code == 404 and not db.store['hidden']
