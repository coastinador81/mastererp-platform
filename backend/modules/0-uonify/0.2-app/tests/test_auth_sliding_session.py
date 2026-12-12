"""Sesión deslizante: cada vuelta del usuario renueva el plazo sin pedir acceso de nuevo."""
from app.security import SESSION_COOKIE, digest
from conftest import client_for, login

DAY = 24 * 60 * 60


def session_row(db, client):
    with db.connect() as connection:
        return connection.execute('''SELECT extract(epoch FROM expires_at-now()) AS left_s,
            extract(epoch FROM expires_at-created_at) AS span_s FROM sessions WHERE token_hash=%s''',
            (digest(client.cookies.get(SESSION_COOKIE)),)).fetchone()


def max_age(response):
    cookie = response.headers.get('set-cookie', '')
    assert cookie.startswith(SESSION_COOKIE + '=') and 'HttpOnly' in cookie
    return int(cookie.split('Max-Age=')[1].split(';')[0])


def test_volver_renueva_la_sesion_y_la_cookie_sin_cambiar_el_token(environment):
    config, provider, db = environment
    with client_for(config, provider) as client:
        login(client, provider)
        token = client.cookies.get(SESSION_COOKIE)
        # Simula una sesión a punto de caducar: le queda una hora.
        with db.connect() as connection:
            connection.execute("UPDATE sessions SET expires_at=now()+interval '1 hour', created_at=now()-interval '20 days'")
        response = client.get('/api/auth/session')
        assert response.json()['authenticated']
        assert max_age(response) > 29 * DAY
        assert client.cookies.get(SESSION_COOKIE) == token
        assert session_row(db, client)['left_s'] > 29 * DAY


def test_el_tope_absoluto_no_se_supera(environment):
    config, provider, db = environment
    with client_for(config, provider) as client:
        login(client, provider)
        with db.connect() as connection:
            connection.execute("UPDATE sessions SET created_at=now()-interval '364 days', expires_at=now()+interval '1 hour'")
        response = client.get('/api/auth/session')
        assert response.json()['authenticated']
        assert max_age(response) <= DAY
        assert session_row(db, client)['span_s'] <= config.session_max_seconds + 1


def test_una_sesion_caducada_o_cerrada_no_se_revive(environment):
    config, provider, db = environment
    with client_for(config, provider) as client:
        login(client, provider)
        token = client.cookies.get(SESSION_COOKIE)
        with db.connect() as connection:
            connection.execute("UPDATE sessions SET expires_at=now()-interval '1 second'")
        assert client.get('/api/auth/session').json() == {'authenticated': False}
        with db.connect() as connection:
            assert connection.execute('SELECT expires_at<now() AS gone FROM sessions WHERE token_hash=%s',
                                      (digest(token),)).fetchone()['gone']
    with client_for(config, provider) as client:
        login(client, provider)
        assert client.post('/api/auth/logout').status_code == 200
        client.cookies.set(SESSION_COOKIE, token)
        assert client.get('/api/auth/session').json() == {'authenticated': False}


def test_cerrar_solo_este_navegador_conserva_los_demas(environment):
    config, provider, db = environment
    with client_for(config, provider) as other, client_for(config, provider) as here:
        login(other, provider)
        login(here, provider)
        assert here.post('/api/auth/logout', json={'scope': 'this'}).status_code == 200
        assert here.get('/api/auth/session').json() == {'authenticated': False}
        assert other.get('/api/auth/session').json()['authenticated']


def test_cerrar_en_todos_los_navegadores(environment):
    config, provider, db = environment
    with client_for(config, provider) as other, client_for(config, provider) as here:
        login(other, provider)
        login(here, provider)
        assert here.post('/api/auth/logout', json={'scope': 'all'}).status_code == 200
        assert other.get('/api/auth/session').json() == {'authenticated': False}
        assert here.post('/api/auth/logout', json={'scope': 'otro'}).status_code == 400


def test_un_cierre_sin_indicar_donde_no_cierra_los_demas_navegadores(environment):
    config, provider, db = environment
    with client_for(config, provider) as other, client_for(config, provider) as here:
        login(other, provider)
        login(here, provider)
        assert here.post('/api/auth/logout').status_code == 200
        assert other.get('/api/auth/session').json()['authenticated']
