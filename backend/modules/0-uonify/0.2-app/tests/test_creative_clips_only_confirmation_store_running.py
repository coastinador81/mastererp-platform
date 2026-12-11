"""El «Crear» del cliente llega cuando el worker ya reclamó el trabajo (estado 'running', sin POST)."""
from app.creative_clips_only_confirmation_store import StoredConfirmableReader


class _Cursor:
    def __init__(self, row):
        self._row = row

    def fetchone(self):
        return self._row


class _Conn:
    def __init__(self, row):
        self.row, self.sql = row, ''

    def execute(self, sql, params=()):
        self.sql = sql
        return _Cursor(self.row)


def test_confirmable_accepts_running_job_not_yet_dispatched():
    conn = _Conn({'?column?': 1})
    result = StoredConfirmableReader().confirmable(
        conn, user_id='u', job_id='j', request_sha256='a' * 64)
    assert result is not None and result.confirmable
    assert "j.status IN ('queued','held','running')" in conn.sql
    assert 'j.dispatch_authorized=false' in conn.sql


def test_not_confirmable_without_row():
    assert StoredConfirmableReader().confirmable(
        _Conn(None), user_id='u', job_id='j', request_sha256='a' * 64) is None
