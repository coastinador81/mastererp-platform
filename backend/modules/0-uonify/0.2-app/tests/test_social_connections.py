"""Nexus · redes sociales: conectar (OAuth) y publicar un vídeo de Drive con el clic del cliente."""
import json
from dataclasses import replace
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

from tests.conftest import client_for, login
from app.social_networks import NETWORKS, SocialError, authorization_url, challenge
from cryptography.fernet import Fernet
from app import social_publish, social_routes


class Answer:
    def __init__(self, data=None, status=200, headers=None):
        self.data, self.status_code, self.headers = data or {}, status, headers or {}
        self.ok = status < 400

    def json(self):
        return self.data


class FakeHttp:
    """Responde como cada red; apunta cada llamada para comprobar qué se envió."""
    def __init__(self):
        self.calls = []

    def _answer(self, method, url, kw):
        self.calls.append((method, url, kw))
        if 'oauth2.googleapis.com/token' in url:
            return Answer({'access_token': 'yt-access', 'refresh_token': 'yt-refresh', 'expires_in': 3600})
        if 'youtube/v3/channels' in url:
            return Answer({'items': [{'id': 'UC1', 'snippet': {'title': 'Kheled'}}]})
        if 'upload/youtube/v3/videos' in url:
            return Answer(headers={'Location': 'https://upload.example/session'})
        if url == 'https://upload.example/session':
            return Answer({'id': 'vid123'})
        return Answer(status=404)

    def get(self, url, **kw):
        return self._answer('GET', url, kw)

    def post(self, url, **kw):
        return self._answer('POST', url, kw)

    def put(self, url, **kw):
        return self._answer('PUT', url, kw)


class FakeDrive:
    def refresh(self, token):
        return 'drive-access'

    def metadata(self, token, identifier):
        return {'mimeType': 'video/mp4', 'size': '11'}

    def content(self, token, identifier, max_bytes=0):
        return b'mp4-content', 'video/mp4', 'pieza.mp4'


def configure(tmp_path, config):
    (tmp_path / 'social-apps.json').write_text(json.dumps({'youtube': {'clientId': 'yt-id', 'clientSecret': 'yt-secret'}}))
    return replace(config, secrets_directory=str(tmp_path))


def connect_youtube(client):
    started = client.post('/api/connections/social/youtube/start', json={'popup': True})
    assert started.status_code == 200
    query = parse_qs(urlsplit(started.json()['authUrl']).query)
    assert query['client_id'] == ['yt-id'] and query['code_challenge_method'] == ['S256']
    back = client.get('/api/connections/social/youtube/callback', params={'state': query['state'][0], 'code': 'c'})
    assert back.status_code == 200
    assert client.get('/api/connections/social/flows/' + started.json()['flowId']).json() == {'status': 'success'}


def test_sin_app_ninguna_red_se_puede_conectar(environment):
    config, provider, database = environment
    with client_for(config, provider) as client:
        login(client, provider)
        networks = client.get('/api/connections/social').json()['networks']
        assert {n['id'] for n in networks} == set(NETWORKS)
        assert all(n['status'] == 'app_pending' for n in networks)
        assert client.post('/api/connections/social/tiktok/start', json={}).json()['error'] == 'app_pending'


def test_conectar_y_publicar_en_youtube_una_sola_vez(environment, tmp_path, monkeypatch):
    config, provider, database = environment
    config = configure(tmp_path, config)
    http = FakeHttp()
    monkeypatch.setattr(social_routes.requests, 'Session', lambda: http)

    class Inline:  # El hilo de fondo corre aquí mismo para comprobar el resultado.
        def __init__(self, target, kwargs, **_):
            self.run = lambda: target(**kwargs)

        def start(self):
            self.run()
    monkeypatch.setattr(social_routes.threading, 'Thread', Inline)
    with client_for(config, provider, drive=FakeDrive()) as client:
        login(client, provider)
        connect_youtube(client)
        youtube = next(n for n in client.get('/api/connections/social').json()['networks'] if n['id'] == 'youtube')
        assert youtube == {'id': 'youtube', 'name': 'YouTube', 'status': 'connected', 'account': 'Kheled', 'privateOnly': True}
        with database.connect() as connection:
            row = connection.execute("SELECT * FROM social_connections WHERE network='youtube'").fetchone()
            assert 'yt-access' not in row['access_encrypted'] and row['refresh_encrypted']
            connection.execute('''INSERT INTO google_drive_connections(user_id,google_subject,email,refresh_encrypted,scope)
                SELECT user_id,'google-test-one','one@example.test',%s,'s' FROM social_connections''',
                (Fernet(config.encryption_key).encrypt(b'drive-refresh').decode(),))
        body = {'fileId': 'abc', 'title': 'Reloj Kheled', 'caption': 'Nuevo', 'requestId': str(uuid4())}
        first = client.post('/api/connections/social/youtube/publications', json=body)
        assert first.status_code == 200
        done = client.get('/api/connections/social/publications/' + first.json()['publication']['id']).json()['publication']
        assert done['status'] == 'published' and done['url'].endswith('vid123')
        uploads = [c for c in http.calls if c[1] == 'https://upload.example/session']
        again = client.post('/api/connections/social/youtube/publications', json=body)
        assert again.json()['publication']['id'] == first.json()['publication']['id']
        assert len([c for c in http.calls if c[1] == 'https://upload.example/session']) == len(uploads) == 1
        assert client.delete('/api/connections/social/youtube').json()['network']['status'] == 'disconnected'


def test_publicar_exige_conexion(environment):
    config, provider, database = environment
    with client_for(config, provider) as client:
        login(client, provider)
        answer = client.post('/api/connections/social/youtube/publications',
                             json={'jobId': 'abc', 'title': 'Reloj', 'caption': '', 'requestId': str(uuid4())})
        assert answer.status_code == 409 and answer.json()['error'] == 'not_connected'


def test_publicar_youtube_en_privado_mientras_no_hay_revision():
    http = FakeHttp()
    result = social_publish.youtube(http, 'tok', {'id': 'UC1'}, b'abc',
                                    {'title': 'Reloj', 'caption': 'Kheled', 'private': True})
    assert result == {'externalId': 'vid123', 'url': 'https://www.youtube.com/watch?v=vid123'}
    body = http.calls[0][2]['json']
    assert body['status']['privacyStatus'] == 'private'


def test_url_de_autorizacion_de_cada_red():
    for network in NETWORKS.values():
        url = authorization_url(network, {'clientId': 'id', 'clientSecret': 's'}, 'https://ai-dev.uonify.com/cb', 'st', 'v')
        query = parse_qs(urlsplit(url).query)
        assert query[network.client_param] == ['id'] and query['state'] == ['st']
        assert ('code_challenge' in query) == network.pkce
    assert challenge('v') != 'v'


def test_errores_saneados():
    class Down(FakeHttp):
        def _answer(self, method, url, kw):
            return Answer(status=401)
    try:
        social_publish.youtube(Down(), 't', {'id': 'x'}, b'a', {'title': 't', 'caption': '', 'private': True})
    except SocialError as error:
        assert error.code == 'reauthorize'
    else:
        raise AssertionError('debía fallar')



def test_tiktok_sin_auditar_pide_cuenta_privada_sin_retirar_el_permiso():
    class Private(FakeHttp):
        def _answer(self, method, url, kw):
            if url.endswith('creator_info/query/'):
                return Answer({'data': {'privacy_level_options': ['SELF_ONLY']}})
            return Answer({'error': {'code': 'unaudited_client_can_only_post_to_private_accounts'}}, status=403)
    try:
        social_publish.tiktok(Private(), 't', {'id': 'x'}, b'a', {'title': 't', 'caption': '', 'private': True})
    except SocialError as error:
        assert error.code == 'private_account_required'
    else:
        raise AssertionError('debía fallar')

def test_una_sola_pieza_por_publicacion(environment):
    config, provider, database = environment
    with client_for(config, provider) as client:
        login(client, provider)
        both = {'jobId': 'a', 'fileId': 'b', 'title': 'Reloj', 'requestId': str(uuid4())}
        assert client.post('/api/connections/social/x/publications', json=both).status_code == 400
        none = {'title': 'Reloj', 'requestId': str(uuid4())}
        assert client.post('/api/connections/social/x/publications', json=none).status_code == 400
