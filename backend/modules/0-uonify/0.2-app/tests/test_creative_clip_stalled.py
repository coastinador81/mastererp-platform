"""Pieza atascada (boceto v3, 11-12-2026): un trabajo «creándose» más de STALLED_AFTER se lee como `stalled`."""
from datetime import datetime, timedelta, timezone

import pytest

from app import creative_clips_only_clip_status as clip_status

NOW = datetime(2026, 12, 11, 21, 0, tzinfo=timezone.utc)
USER = {'id': '432cc36c-0000-4000-8000-000000000001'}


class _Result:
    def __init__(self, row):
        self.row = row

    def fetchone(self):
        return self.row


class _Conn:
    def __init__(self, job_status, created_at):
        self.job_status, self.created_at = job_status, created_at

    def execute(self, sql, params=()):
        if 'FROM creative_execution_approvals' in sql:
            return _Result({'id': 'job-1'})
        if 'SELECT created_at FROM creative_execution_jobs' in sql:
            return _Result({'created_at': self.created_at})
        if 'SELECT status FROM creative_execution_jobs' in sql:
            return _Result({'status': self.job_status})
        return _Result(None)


QUOTE = {'id': 'q-1', 'expires_at': NOW + timedelta(hours=1), 'quote_snapshot': {}}


@pytest.mark.parametrize('job_status', ['running', 'unknown'])
def test_creandose_horas_despues_es_stalled(job_status):
    c = _Conn(job_status, NOW - clip_status.STALLED_AFTER - timedelta(minutes=1))
    assert clip_status.quote_job_status(c, USER, QUOTE, NOW) == {'quoteId': 'q-1', 'status': 'stalled', 'jobId': 'job-1'}


def test_creandose_reciente_sigue_creating():
    c = _Conn('running', NOW - timedelta(minutes=10))
    assert clip_status.quote_job_status(c, USER, QUOTE, NOW)['status'] == 'creating'


def test_sin_fecha_no_se_declara_atascada():
    c = _Conn('running', None)
    assert clip_status.quote_job_status(c, USER, QUOTE, NOW)['status'] == 'creating'


class _SyncConn(_Conn):
    def execute(self, sql, params=()):
        if 'SELECT status, finished_at FROM creative_execution_jobs' in sql:
            return _Result({'status': self.job_status, 'finished_at': NOW - timedelta(minutes=1)})
        return super().execute(sql, params)


def _quote(kind):
    return {**QUOTE, 'quote_snapshot': {'execution': {'requestOperations': [{'kind': kind}]}}}


def test_imagen_unknown_es_stalled_al_momento():
    """15-12 (ai-dev): Google dio 5xx a una imagen; la tarjeta seguía «creándose» 2 h. Una imagen no llega después."""
    c = _SyncConn('unknown', NOW - timedelta(minutes=2))
    assert clip_status.quote_job_status(c, USER, _quote('image_generation'), NOW)['status'] == 'stalled'


@pytest.mark.parametrize('job_status,kind', [('running', 'image_generation'), ('unknown', 'text_to_video')])
def test_imagen_en_curso_o_video_unknown_siguen_creating(job_status, kind):
    c = _SyncConn(job_status, NOW - timedelta(minutes=2))
    assert clip_status.quote_job_status(c, USER, _quote(kind), NOW)['status'] == 'creating'
