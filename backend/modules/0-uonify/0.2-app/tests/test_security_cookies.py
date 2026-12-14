"""Transport policy from server configuration, including matching deletion cookies."""
import pytest
from starlette.responses import Response
from app.security import set_cookie, clear_cookie


@pytest.mark.parametrize('origin,secure', [
    ('http://127.0.0.1:5173', False),
    ('https://dev.uonify.com', True),
    ('https://ai-dev.uonify.com', True),
    ('https://uonify.example.test', True),
])
def test_cookie_transport_policy(monkeypatch, origin, secure):
    monkeypatch.setenv('UONIFY_ORIGIN', origin)
    response = Response()
    set_cookie(response, 'test_session', 'fake-value', 600, '/api/auth')
    clear_cookie(response, 'test_session', '/api/auth')
    cookies = response.headers.getlist('set-cookie')
    assert len(cookies) == 2
    for cookie in cookies:
        assert ('; Secure' in cookie) is secure
        assert 'HttpOnly' in cookie and 'SameSite=lax' in cookie
        assert 'Path=/api/auth' in cookie


def test_default_remains_usable_for_local_http(monkeypatch):
    monkeypatch.delenv('UONIFY_ORIGIN', raising=False)
    response = Response()
    set_cookie(response, 'test_session', 'fake-value', 600)
    assert '; Secure' not in response.headers['set-cookie']
