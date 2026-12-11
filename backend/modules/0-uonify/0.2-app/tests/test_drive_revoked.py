"""A credential Google revoked (invalid_grant) leaves the Drive card in
«Volver a autorizar» instead of «Conectado» (prueba en ai-dev, 11-12-2026)."""
from types import SimpleNamespace

import pytest

from app import uony_semantic_worker as sw
from app.google_cloud_provider import CloudError


class _Conn:
    def __init__(self, log):
        self.log = log

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, params=()):
        self.log.append((' '.join(sql.split()), params))


def test_revoked_drive_token_marks_reauthorize(monkeypatch):
    log = []
    row = {'refresh_encrypted': 'enc', 'google_subject': 'sub'}

    class Drive:
        def refresh(self, token):
            raise CloudError('reauthorize')

    materials = SimpleNamespace(
        credentials=lambda c, user, refresh, expected_project_id: [(row, None)],
        _tokens={}, drive=Drive(),
        cipher=SimpleNamespace(decrypt=lambda b: b'rt'))
    worker = SimpleNamespace(database=SimpleNamespace(connect=lambda: _Conn(log)),
                             validate=lambda c, job, body: None, materials=materials)
    monkeypatch.setattr(sw, '_credential_fingerprints', lambda rows: [])
    with pytest.raises(CloudError) as raised:
        sw._drive_token(worker, {'id': 'u1'}, {'project_id': 'p'}, None, {})
    assert raised.value.code == 'reauthorize'
    updates = [entry for entry in log if entry[0].startswith('UPDATE google_drive_connections')]
    assert updates == [("UPDATE google_drive_connections SET status='reauthorize' "
                        'WHERE user_id=%s AND google_subject=%s AND refresh_encrypted=%s',
                        ('u1', 'sub', 'enc'))]


def test_other_drive_failure_keeps_connection(monkeypatch):
    log = []
    row = {'refresh_encrypted': 'enc', 'google_subject': 'sub'}

    class Drive:
        def refresh(self, token):
            raise CloudError()

    materials = SimpleNamespace(
        credentials=lambda c, user, refresh, expected_project_id: [(row, None)],
        _tokens={}, drive=Drive(), cipher=SimpleNamespace(decrypt=lambda b: b'rt'))
    worker = SimpleNamespace(database=SimpleNamespace(connect=lambda: _Conn(log)),
                             validate=lambda c, job, body: None, materials=materials)
    monkeypatch.setattr(sw, '_credential_fingerprints', lambda rows: [])
    with pytest.raises(CloudError):
        sw._drive_token(worker, {'id': 'u1'}, {'project_id': 'p'}, None, {})
    assert not [e for e in log if e[0].startswith('UPDATE')]
