"""15-12-2026 (ai-dev): Google dio un 5xx a una imagen de Nano Banana y la pieza se quedó «creándose». Una imagen es
síncrona y un 5xx no se cobra: la sesión del handler repite ese POST una vez. Nada más se repite."""
import pytest

from app import creative_google_image_retry as retry
from app.creative_image_contracts import IMAGE_MODELS

BASE = 'https://aiplatform.googleapis.com/v1/projects/uonify-757ec8c3ab3245ffa45d/locations/global/publishers/google/models/'
IMAGE = BASE + sorted(IMAGE_MODELS)[0] + ':generateContent'


class _Response:
    def __init__(self, status):
        self.status_code, self.closed = status, False

    def close(self):
        self.closed = True


class _Session:
    def __init__(self, *statuses):
        self.statuses, self.calls = list(statuses), []

    def request(self, method, url, **options):
        self.calls.append((method, url, options))
        return _Response(self.statuses.pop(0))


@pytest.fixture(autouse=True)
def _no_wait(monkeypatch):
    monkeypatch.setattr(retry, 'IMAGE_RETRY_WAIT_SECONDS', 0)


def test_image_5xx_is_posted_once_more_and_the_second_answer_counts():
    inner = _Session(504, 200)
    response = retry.ImageRetrySession(inner).request('POST', IMAGE, json={'a': 1}, timeout=(10, 120))
    assert response.status_code == 200
    assert [c[2]['json'] for c in inner.calls] == [{'a': 1}, {'a': 1}]


def test_only_one_retry():
    inner = _Session(503, 503)
    assert retry.ImageRetrySession(inner).request('POST', IMAGE).status_code == 503
    assert len(inner.calls) == 2


@pytest.mark.parametrize('status', [200, 400, 408, 409, 429, 499])
def test_other_answers_are_not_repeated(status):
    inner = _Session(status)
    retry.ImageRetrySession(inner).request('POST', IMAGE)
    assert len(inner.calls) == 1


@pytest.mark.parametrize('url', [
    BASE + 'veo-3.1-generate-001:predictLongRunning',
    BASE + 'gemini-3.8-flash:generateContent',
    'https://texttospeech.googleapis.com/v1/text:synthesize',
])
def test_video_text_and_voice_are_never_repeated(url):
    inner = _Session(503)
    retry.ImageRetrySession(inner).request('POST', url)
    assert len(inner.calls) == 1


def test_get_is_not_repeated_and_other_attributes_pass_through():
    inner = _Session(503)
    inner.close = lambda: 'closed'
    wrapped = retry.ImageRetrySession(inner)
    wrapped.request('GET', IMAGE)
    assert len(inner.calls) == 1 and wrapped.close() == 'closed'
