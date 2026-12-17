"""Biblioteca del Estudio en una sola lectura (pruebas de ai-dev, 17-12-2026): GET /api/uony/estudio/library/jobs.

Mismas reglas que la ruta de una pieza (sesión, piloto, hilo Estudio y cotización del usuario EN ese hilo) sobre la
base falsa del motor 090. Y require_user: las lecturas ya no bloquean la fila del usuario.
"""
import hashlib
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from urllib.parse import quote as escape

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import creative_estudio_library_jobs as library
from app.creative_estudio_media_cache import MediaDiskCache
from app.onboarding import require_user
from app.security import SESSION_COOKIE
from clips_only_ledger_fake import Ledger

NOW = datetime.now(timezone.utc)
USER = {'id': '6f2c1d4e-8a3b-4c5d-9e0f-112233445566', 'google_subject': 'google-subject-dueno'}
OTHER = {'id': '0b9d6c1a-2e3f-4a5b-8c7d-665544332211', 'google_subject': 'google-subject-otro'}
THREAD = 'estudio-clip:thread-1'


def _get(ledger, items, *, user=USER, pilot=(USER['id'],)):
    app = FastAPI()
    app.include_router(library.routes(
        SimpleNamespace(origin='http://testserver', creative_upload_pilot_user_ids=pilot), ledger.database()))
    client = TestClient(app)
    if user:
        client.cookies.set(SESSION_COOKIE, ledger.login(user))
    return client.get('/api/uony/estudio/library/jobs?items=' + escape(','.join(items), safe=''))


def test_reads_many_pieces_in_one_request_and_one_connection():
    ledger = Ledger()
    first = ledger.quote(USER, THREAD, NOW + timedelta(hours=1))
    second = ledger.quote(USER, 'estudio-clip:thread-2', NOW + timedelta(hours=1))
    response = _get(ledger, [f'{THREAD}~{first}', f'estudio-clip:thread-2~{second}'])
    assert response.status_code == 200
    items = response.json()['items']
    assert [(i['quoteId'], i['status']) for i in items] == [(first, 'quoted'), (second, 'quoted')]
    assert ledger.connections == 1


def test_a_piece_of_another_user_or_thread_is_not_found_without_hiding_the_rest():
    ledger = Ledger()
    mine = ledger.quote(USER, THREAD, NOW + timedelta(hours=1))
    theirs = ledger.quote(OTHER, THREAD, NOW + timedelta(hours=1))
    items = _get(ledger, [f'{THREAD}~{theirs}', f'thread-1~{mine}', f'{THREAD}~no-uuid', f'{THREAD}~{mine}']).json()['items']
    assert [i.get('error') for i in items] == ['status_not_found'] * 3 + [None]
    assert items[-1]['status'] == 'quoted'


def test_outside_the_pilot_or_without_session_it_reads_nothing():
    ledger = Ledger()
    quote = ledger.quote(USER, THREAD, NOW + timedelta(hours=1))
    assert _get(ledger, [f'{THREAD}~{quote}'], pilot=()).status_code == 403
    assert _get(ledger, [f'{THREAD}~{quote}'], user=None).status_code == 401


def test_parse_items_dedupes_and_caps():
    assert library.parse_items('a~1,a~1,,b~2,c~') == [('a', '1'), ('b', '2')]
    too_many = ','.join(f't~{n}' for n in range(library.MAX_ITEMS + 1))
    try:
        library.parse_items(too_many)
    except Exception as error:  # noqa: BLE001
        assert getattr(error, 'status_code', None) == 400
    else:
        raise AssertionError('debía rechazar más de MAX_ITEMS')


class _Connection:
    def __init__(self):
        self.sql = []

    def execute(self, sql, params=()):
        self.sql.append(sql)
        return SimpleNamespace(fetchone=lambda: {'id': 'u1', 'deletion_requested_at': None})


def test_reads_do_not_lock_the_user_row_but_writes_still_do():
    for method, locks in (('GET', False), ('HEAD', False), ('POST', True), ('DELETE', True), (None, True)):
        connection = _Connection()
        request = SimpleNamespace(cookies={SESSION_COOKIE: 'token'}, **({'method': method} if method else {}))
        require_user(connection, request)
        assert ('FOR UPDATE OF users' in connection.sql[0]) is locks, method


def test_media_copy_is_published_only_when_whole_and_verified(tmp_path):
    data = b'video-bytes' * 100
    receipt = SimpleNamespace(sha256=hashlib.sha256(data).hexdigest(), byte_size=len(data))
    cache = MediaDiskCache(str(tmp_path))
    partial = cache.writer(receipt)
    partial.write(data[:50])
    partial.close()
    assert cache.hit(receipt) is None
    whole = cache.writer(receipt)
    assert cache.writer(receipt) is None  # una sola copia a la vez
    whole.write(data)
    whole.close()
    assert cache.hit(receipt).read_bytes() == data
    assert cache.writer(receipt) is None  # ya está
    wrong = SimpleNamespace(sha256='0' * 64, byte_size=len(data))
    bad = cache.writer(wrong)
    bad.write(data)
    bad.close()
    assert cache.hit(wrong) is None
