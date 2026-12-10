from dataclasses import replace
from app.security import SESSION_COOKIE, OAUTH_COOKIE
from conftest import Provider, client_for, login

FORM = {'Content-Type': 'application/x-www-form-urlencoded',
        'Sec-Fetch-Mode': 'navigate', 'Sec-Fetch-Dest': 'document', 'Sec-Fetch-Site': 'same-site'}


class OneTapProvider(Provider):
    def one_tap_identity(self, credential, nonce):
        # El real valida firma, aud, iss y exp con google-auth; aquí el token de prueba es «nonce:sub».
        token_nonce, _, subject = credential.partition(':')
        if token_nonce != nonce:
            raise ValueError('Invalid nonce')
        return {'sub': subject or self.subject, 'email': self.email, 'name': 'Persona de prueba'}


def public(client):
    # En DEV nginx llama a la API con Host interno; el TestClient usa la base de la configuración.
    client.headers['Host'] = 'api'
    return client


def start(client, origin):
    response = client.get('/api/auth/google/one-tap/start',
                          headers={'Origin': origin, 'Sec-Fetch-Mode': 'cors', 'Sec-Fetch-Site': 'same-site'})
    assert response.status_code == 200
    return response


def submit(client, origin, credential, state):
    return client.post('/api/auth/google/one-tap', content=f'credential={credential}&state={state}',
                       headers={**FORM, 'Origin': origin})


def test_one_tap_desde_la_web_publica_entra_con_sesion(environment):
    config, _, db = environment
    config = replace(config, origin='https://ai-dev.uonify.com')
    provider = OneTapProvider()
    with client_for(config, provider) as client:
        public(client)
        begun = start(client, 'https://dev.uonify.com')
        data = begun.json()
        assert data['enabled'] and data['clientId'] == 'test-client' and data['state'].startswith('onetap_')
        assert begun.headers['access-control-allow-origin'] == 'https://dev.uonify.com'
        assert begun.headers['access-control-allow-credentials'] == 'true'
        done = submit(client, 'https://dev.uonify.com', data['nonce'] + ':google-test-one', data['state'])
        assert done.status_code == 303 and done.headers['location'] == config.return_url
        assert client.cookies.get(SESSION_COOKIE)
        session = client.get('/api/auth/session').json()
        assert session['authenticated'] and session['email'] == 'one@example.test'
        # Ya con sesión, la web no vuelve a ofrecer One Tap.
        assert start(client, 'https://dev.uonify.com').json() == {'enabled': False, 'authenticated': True}


def test_one_tap_reutiliza_el_mismo_usuario_que_el_boton_de_google(environment):
    config, _, db = environment
    provider = OneTapProvider()
    with client_for(config, provider) as client:
        login(client, provider)
        first = client.get('/api/auth/session').json()
        client.post('/api/auth/logout')
        data = start(client, config.origin).json()
        assert submit(client, config.origin, data['nonce'] + ':google-test-one', data['state']).status_code == 303
    with db.connect() as connection:
        assert connection.execute('SELECT count(*) AS n FROM users').fetchone()['n'] == 1
    assert first['authenticated']


def test_one_tap_rechaza_origen_ajeno(environment):
    config, _, db = environment
    config = replace(config, origin='https://ai-dev.uonify.com')
    with client_for(config, OneTapProvider()) as client:
        public(client)
        assert client.get('/api/auth/google/one-tap/start', headers={'Origin': 'https://evil.example'}).status_code == 403
        data = start(client, 'https://uonify.com').json()
        assert submit(client, 'https://evil.example', data['nonce'] + ':x', data['state']).status_code == 403
        assert not client.cookies.get(SESSION_COOKIE)


def test_one_tap_exige_nonce_y_navegador_del_intento(environment):
    config, _, db = environment
    provider = OneTapProvider()
    with client_for(config, provider) as owner, client_for(config, provider) as attacker:
        data = start(owner, config.origin).json()
        # Token con otro nonce: rechazado y el intento queda consumido.
        bad = submit(owner, config.origin, 'otro-nonce:google-test-one', data['state'])
        assert 'provider_error' in bad.headers['location'] and not owner.cookies.get(SESSION_COOKIE)
        again = submit(owner, config.origin, data['nonce'] + ':google-test-one', data['state'])
        assert 'invalid_state' in again.headers['location']
        # Estado de otro navegador: rechazado.
        data = start(owner, config.origin).json()
        stolen = submit(attacker, config.origin, data['nonce'] + ':google-test-one', data['state'])
        assert 'invalid_state' in stolen.headers['location'] and not attacker.cookies.get(SESSION_COOKIE)


def test_el_estado_de_one_tap_no_vale_en_el_callback(environment):
    config, _, db = environment
    provider = OneTapProvider()
    with client_for(config, provider) as client:
        data = start(client, config.origin).json()
        done = client.get('/api/auth/google/callback', params={'state': data['state'], 'code': 'x'})
        assert 'invalid_state' in done.headers['location'] and not client.cookies.get(SESSION_COOKIE)


def test_one_tap_apagado_con_login_federado(environment):
    config, _, db = environment
    config = replace(config, login_provider='cognito_google')
    with client_for(config, OneTapProvider()) as client:
        assert start(client, config.origin).json() == {'enabled': False}
        assert client.get('/api/auth/config').json()['oneTap'] is False
        done = submit(client, config.origin, 'x:y', 'onetap_x')
        assert done.status_code == 303 and 'google_not_configured' in done.headers['location']


def test_google_valida_el_token_de_one_tap(monkeypatch):
    import pytest
    from types import SimpleNamespace
    from app import google
    seen = {}
    claims = {'nonce': 'n1', 'sub': 's1', 'email': 'a@example.test', 'email_verified': True, 'azp': 'cid', 'name': 'A'}

    def verify(token, request, audience):
        seen['audience'] = audience
        return dict(claims)
    monkeypatch.setattr(google, 'verify_oauth2_token', verify)
    provider = google.GoogleProvider(SimpleNamespace(google_client_id='cid'))
    assert provider.one_tap_identity('t', 'n1') == {'sub': 's1', 'email': 'a@example.test', 'name': 'A'}
    assert seen['audience'] == 'cid'
    with pytest.raises(ValueError):
        provider.one_tap_identity('t', 'otro')
    claims['email_verified'] = False
    with pytest.raises(ValueError):
        provider.one_tap_identity('t', 'n1')
