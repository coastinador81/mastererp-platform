"""Redes sociales de Nexus: autorización OAuth de cada red y datos públicos de la cuenta.

Cada red necesita su app de desarrollador. Sus credenciales viven en `social-apps.json` del directorio de
secretos del servidor (`/run/uonify`); sin el fichero, o sin la red dentro, esa red queda «pendiente de
app» y no se puede conectar (cerrado por ausencia). Nunca salen al navegador ni al modelo.

Formato de `social-apps.json`:
    {"youtube": {"clientId": "...", "clientSecret": "..."}, "tiktok": {...}, "meta": {...},
     "threads": {...}, "linkedin": {...}, "x": {...}, "stagingBucket": "...", "stagingRegion": "..."}
`meta` sirve a la vez a Facebook e Instagram (una sola app de Meta con los dos casos de uso).
"""
from base64 import b64encode, urlsafe_b64encode
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlencode
import json
import logging

import requests

GRAPH = 'https://graph.facebook.com/v24.0'
TIMEOUT = 20


class SocialError(Exception):
    """Fallo saneado: `code` es estable y nunca lleva datos del proveedor."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class Network:
    id: str
    name: str
    app: str                      # clave de credenciales en social-apps.json
    authorize: str
    token: str
    scopes: tuple[str, ...]
    pkce: bool = False
    scope_separator: str = ' '
    client_param: str = 'client_id'
    basic_auth: bool = False      # la red pide las credenciales en la cabecera Authorization
    private_until_review: bool = False


NETWORKS = {n.id: n for n in (
    Network('youtube', 'YouTube', 'youtube', 'https://accounts.google.com/o/oauth2/v2/auth',
            'https://oauth2.googleapis.com/token',
            ('https://www.googleapis.com/auth/youtube.upload', 'https://www.googleapis.com/auth/youtube.readonly'),
            pkce=True, private_until_review=True),
    Network('tiktok', 'TikTok', 'tiktok', 'https://www.tiktok.com/v2/auth/authorize/',
            'https://open.tiktokapis.com/v2/oauth/token/', ('user.info.basic', 'video.publish'),
            scope_separator=',', client_param='client_key', private_until_review=True),
    Network('facebook', 'Facebook', 'meta', 'https://www.facebook.com/v24.0/dialog/oauth',
            GRAPH + '/oauth/access_token',
            ('pages_show_list', 'pages_read_engagement', 'pages_manage_posts', 'business_management'),
            scope_separator=','),
    Network('instagram', 'Instagram', 'meta', 'https://www.facebook.com/v24.0/dialog/oauth',
            GRAPH + '/oauth/access_token',
            ('pages_show_list', 'pages_read_engagement', 'business_management', 'instagram_basic',
             'instagram_content_publish'), scope_separator=','),
    Network('threads', 'Threads', 'threads', 'https://threads.net/oauth/authorize',
            'https://graph.threads.net/oauth/access_token', ('threads_basic', 'threads_content_publish'),
            scope_separator=','),
    Network('linkedin', 'LinkedIn', 'linkedin', 'https://www.linkedin.com/oauth/v2/authorization',
            'https://www.linkedin.com/oauth/v2/accessToken', ('openid', 'profile', 'w_member_social')),
    Network('x', 'X', 'x', 'https://x.com/i/oauth2/authorize', 'https://api.x.com/2/oauth2/token',
            ('tweet.read', 'tweet.write', 'users.read', 'media.write', 'offline.access'),
            pkce=True, basic_auth=True),
)}


def load_apps(directory):
    """Credenciales de las apps; un fichero ausente o mal escrito deja todas las redes cerradas."""
    path = Path(directory) / 'social-apps.json'
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text())
        if not isinstance(data, dict):
            raise ValueError
    except (OSError, ValueError):
        logging.getLogger(__name__).warning('social-apps.json no es válido: las redes sociales quedan cerradas.')
        return {}
    return data


def app_for(apps, network):
    app = apps.get(network.app)
    if isinstance(app, dict) and app.get('clientId') and app.get('clientSecret'):
        return app
    return None


def challenge(verifier):
    return urlsafe_b64encode(sha256(verifier.encode()).digest()).rstrip(b'=').decode()


def authorization_url(network, app, redirect_uri, state, verifier):
    params = {network.client_param: app['clientId'], 'redirect_uri': redirect_uri, 'response_type': 'code',
              'state': state, 'scope': network.scope_separator.join(network.scopes)}
    if network.pkce:
        params |= {'code_challenge': challenge(verifier), 'code_challenge_method': 'S256'}
    if network.id == 'youtube':
        params |= {'access_type': 'offline', 'prompt': 'consent', 'include_granted_scopes': 'true'}
    return network.authorize + '?' + urlencode(params)


def _token_call(http, network, app, form):
    headers = {'Accept': 'application/json'}
    if network.basic_auth:
        pair = f"{app['clientId']}:{app['clientSecret']}".encode()
        headers['Authorization'] = 'Basic ' + b64encode(pair).decode()
    else:
        form = {network.client_param: app['clientId'], 'client_secret': app['clientSecret'], **form}
    try:
        response = http.post(network.token, data=form, headers=headers, timeout=TIMEOUT)
    except requests.RequestException as error:
        raise SocialError('network_unavailable') from error
    if response.status_code in (400, 401):
        raise SocialError('reauthorize')
    if not response.ok:
        raise SocialError('network_unavailable')
    data = response.json()
    if 'error' in data and not data.get('access_token'):
        raise SocialError('reauthorize')
    return data


def exchange(http, network, app, code, redirect_uri, verifier):
    form = {'grant_type': 'authorization_code', 'code': code, 'redirect_uri': redirect_uri}
    if network.pkce:
        form['code_verifier'] = verifier
    data = _token_call(http, network, app, form)
    if network.app == 'meta':
        data = _get(http, GRAPH + '/oauth/access_token', {
            'grant_type': 'fb_exchange_token', 'client_id': app['clientId'],
            'client_secret': app['clientSecret'], 'fb_exchange_token': data['access_token']})
    if network.id == 'threads':
        data = _get(http, 'https://graph.threads.net/access_token', {
            'grant_type': 'th_exchange_token', 'client_secret': app['clientSecret'],
            'access_token': data['access_token']})
    return tokens(data)


def refresh(http, network, app, refresh_token):
    """Token vigente a partir del guardado. Meta no refresca: sus tokens de página no caducan."""
    if network.id == 'threads':
        return tokens(_get(http, 'https://graph.threads.net/refresh_access_token',
                           {'grant_type': 'th_refresh_token', 'access_token': refresh_token}))
    return tokens(_token_call(http, network, app, {'grant_type': 'refresh_token', 'refresh_token': refresh_token}))


def tokens(data):
    access = data.get('access_token')
    if not access:
        raise SocialError('reauthorize')
    return {'access': access, 'refresh': data.get('refresh_token') or '', 'expiresIn': int(data.get('expires_in') or 0)}


def _get(http, url, params=None, token=None):
    headers = {'Authorization': 'Bearer ' + token} if token else {}
    try:
        response = http.get(url, params=params, headers=headers, timeout=TIMEOUT)
    except requests.RequestException as error:
        raise SocialError('network_unavailable') from error
    if response.status_code in (401, 403):
        raise SocialError('reauthorize')
    if not response.ok:
        raise SocialError('network_unavailable')
    return response.json()


def account(http, network, access):
    """Cuenta donde se publicará: id interno (solo servidor) y nombre visible. Meta elige la primera página."""
    if network.id == 'youtube':
        items = _get(http, 'https://www.googleapis.com/youtube/v3/channels',
                     {'part': 'snippet', 'mine': 'true'}, access).get('items') or []
        if not items:
            raise SocialError('no_channel')
        return {'id': items[0]['id'], 'name': items[0]['snippet']['title']}
    if network.id == 'tiktok':
        user = _get(http, 'https://open.tiktokapis.com/v2/user/info/',
                    {'fields': 'open_id,display_name'}, access).get('data', {}).get('user', {})
        return {'id': user.get('open_id', ''), 'name': user.get('display_name') or 'TikTok'}
    if network.app == 'meta':
        pages = _get(http, GRAPH + '/me/accounts', {
            'fields': 'id,name,access_token,instagram_business_account{id,username}'}, access).get('data') or []
        if network.id == 'instagram':
            pages = [p for p in pages if p.get('instagram_business_account')]
            if not pages:
                raise SocialError('no_instagram')
            ig = pages[0]['instagram_business_account']
            return {'id': ig['id'], 'name': '@' + ig.get('username', ''), 'token': pages[0]['access_token']}
        if not pages:
            raise SocialError('no_page')
        return {'id': pages[0]['id'], 'name': pages[0]['name'], 'token': pages[0]['access_token']}
    if network.id == 'threads':
        me = _get(http, 'https://graph.threads.net/v1.0/me', {'fields': 'id,username'}, access)
        return {'id': me['id'], 'name': '@' + me.get('username', '')}
    if network.id == 'linkedin':
        me = _get(http, 'https://api.linkedin.com/v2/userinfo', token=access)
        return {'id': 'urn:li:person:' + me['sub'], 'name': me.get('name') or 'LinkedIn'}
    me = _get(http, 'https://api.x.com/2/users/me', token=access).get('data', {})
    return {'id': me.get('id', ''), 'name': '@' + me.get('username', '')}
