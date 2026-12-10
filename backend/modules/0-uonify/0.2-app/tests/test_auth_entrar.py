from app.security import SESSION_COOKIE, OAUTH_COOKIE
from conftest import client_for, login

NAV = {'Sec-Fetch-Mode': 'navigate', 'Sec-Fetch-Dest': 'document', 'Sec-Fetch-Site': 'cross-site'}


def test_entrar_desde_la_web_lleva_a_google_y_vuelve_con_sesion(environment):
    config, provider, db = environment
    with client_for(config, provider) as client:
        start = client.get('/api/auth/google/entrar', headers=NAV, follow_redirects=False)
        assert start.status_code == 303 and start.headers['location'].startswith('http')
        assert client.cookies.get(OAUTH_COOKIE)
        done = client.get('/api/auth/google/callback', params={'state': provider.state, 'code': 'x'})
        assert done.status_code == 303 and done.headers['location'] == config.return_url
        session = client.get('/api/auth/session').json()
        assert session['authenticated'] and session['onboarding']['step'] == 'terms'


def test_entrar_con_sesion_va_directo_a_la_app(environment):
    config, provider, db = environment
    with client_for(config, provider) as client:
        login(client, provider)
        again = client.get('/api/auth/google/entrar', headers=NAV, follow_redirects=False)
        assert again.status_code == 303 and again.headers['location'] == config.return_url


def test_entrar_rechaza_peticiones_que_no_son_navegacion(environment):
    config, provider, db = environment
    with client_for(config, provider) as client:
        for headers in ({'Sec-Fetch-Mode': 'cors', 'Sec-Fetch-Dest': 'empty'},
                        {'Sec-Fetch-Mode': 'navigate', 'Sec-Fetch-Dest': 'iframe'}):
            assert client.get('/api/auth/google/entrar', headers=headers, follow_redirects=False).status_code == 400
        assert not client.cookies.get(SESSION_COOKIE)


def test_entrar_con_estado_de_otro_navegador_falla(environment):
    config, provider, db = environment
    with client_for(config, provider) as owner, client_for(config, provider) as attacker:
        owner.get('/api/auth/google/entrar', headers=NAV, follow_redirects=False)
        stolen = attacker.get('/api/auth/google/callback', params={'state': provider.state, 'code': 'x'})
        assert 'invalid_state' in stolen.headers['location']
