"""Nexus · redes sociales: conectar cada red y publicar en ella un vídeo de Estudio guardado en Drive.

GET    /api/connections/social                         → estado de cada red (sin tokens ni ids internos)
POST   /api/connections/social/{red}/start             → {authUrl, flowId}: abre la ventana de la red
GET    /api/connections/social/flows/{flowId}          → estado de esa ventana
GET    /api/connections/social/{red}/callback          → retorno OAuth de la red
DELETE /api/connections/social/{red}                   → desconectar
POST   /api/connections/social/{red}/publications      → publicar una pieza de Estudio (jobId) o un MP4 de Drive (fileId)
GET    /api/connections/social/publications/{id}       → estado de esa publicación

Publicar es un acto del cliente: solo esta ruta, con su sesión y su origen, publica. Uony no tiene
herramienta para publicar. Tablas de la migración 158 (`social_*`), todas en cascada desde `users`.
"""
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4
import threading

import requests
from cryptography.fernet import Fernet
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import Field

from .drive_popup import result_page
from .onboarding import StrictBody, require_user
from .security import SESSION_COOKIE, clear_cookie, digest, limit_start, random_token, require_origin, set_cookie
from .social_networks import NETWORKS, SocialError, account, app_for, authorization_url, exchange, load_apps, refresh
from .social_publish import publish
from .social_schema import ensure_schema
from .social_store import (MESSAGES, cloud_video, drive_video, public_link, public_publication, row_status, save_connection,
                           set_publication)

COOKIE = 'uonify_social_oauth'
PATH = '/api/connections/social'


class StartBody(StrictBody):
    popup: bool = True


class PublishBody(StrictBody):
    """La pieza: `jobId` (Estudio, en el bucket del cliente) o `fileId` (un MP4 de su Drive). Solo uno."""
    jobId: str | None = Field(default=None, pattern=r'^[A-Za-z0-9_-]{1,200}$')
    fileId: str | None = Field(default=None, pattern=r'^[A-Za-z0-9_-]{1,200}$')
    title: str = Field(min_length=1, max_length=200)
    caption: str = Field(default='', max_length=3000)
    requestId: UUID = Field(strict=False)


def routes(settings, database, drive, cloud=None, http=None, spawn=None):
    router = APIRouter(prefix=PATH, dependencies=[Depends(lambda: ensure_schema(database))])
    cipher = Fernet(settings.encryption_key)
    http = http or requests.Session()
    apps = lambda: load_apps(settings.secrets_directory)  # noqa: E731 — se relee: añadir una app no pide reinicio.
    redirect = lambda network: f'{settings.origin}{PATH}/{network}/callback'  # noqa: E731

    def _spawn(target, kwargs):
        threading.Thread(target=target, kwargs=kwargs, name='social-publish', daemon=True).start()
    spawn = spawn or _spawn

    def network_of(network_id):
        network = NETWORKS.get(network_id)
        if not network:
            raise HTTPException(404, detail={'error': 'unknown_network', 'message': 'Esa red no está en Nexus.'})
        return network

    @router.get('')
    def status(request: Request):
        with database.connect() as connection:
            user = require_user(connection, request)
            rows = {r['network']: r for r in connection.execute(
                'SELECT network,status,account_name,private_only FROM social_connections WHERE user_id=%s',
                (user['id'],)).fetchall()}
        configured = apps()
        return {'networks': [row_status(n, rows.get(n.id), bool(app_for(configured, n))) for n in NETWORKS.values()]}

    @router.post('/{network_id}/start')
    def start(network_id: str, request: Request, body: StartBody = StartBody()):
        require_origin(request, settings.origin)
        network = network_of(network_id)
        app = app_for(apps(), network)
        if not app:
            raise HTTPException(503, detail={'error': 'app_pending', 'message': MESSAGES['app_pending']})
        limit_start(database, request, 'social')
        state, browser, verifier = 'social_' + random_token(), random_token(), random_token()
        with database.connect() as connection:
            user = require_user(connection, request)
            connection.execute('DELETE FROM social_oauth_attempts WHERE expires_at<now() OR (user_id=%s AND network=%s)',
                               (user['id'], network.id))
            connection.execute('''INSERT INTO social_oauth_attempts(state_hash,user_id,network,session_hash,browser_hash,
                verifier_encrypted,expires_at) VALUES(%s,%s,%s,%s,%s,%s,%s)''',
                (digest(state), user['id'], network.id, digest(request.cookies.get(SESSION_COOKIE, '')),
                 digest(browser), cipher.encrypt(verifier.encode()).decode(),
                 datetime.now(timezone.utc) + timedelta(minutes=10)))
        response = JSONResponse({'authUrl': authorization_url(network, app, redirect(network.id), state, verifier),
                                 'flowId': digest(state)})
        set_cookie(response, COOKIE, browser, 600, PATH)
        return response

    @router.get('/flows/{flow_id}')
    def flow(flow_id: str, request: Request):
        with database.connect() as connection:
            user = require_user(connection, request)
            row = connection.execute('''SELECT flow_status,error_code FROM social_oauth_attempts
                WHERE state_hash=%s AND user_id=%s AND session_hash=%s''',
                (flow_id, user['id'], digest(request.cookies.get(SESSION_COOKIE, '')))).fetchone()
        if not row:
            raise HTTPException(404, detail={'error': 'flow_expired', 'message': 'La conexión ha caducado. Vuelve a intentarlo.'})
        return {'status': row['flow_status'], **({'error': row['error_code']} if row['error_code'] else {})}

    def finish(state, error=None):
        with database.connect() as connection:
            connection.execute("UPDATE social_oauth_attempts SET flow_status=%s,error_code=%s WHERE state_hash=%s",
                               ('error' if error else 'success', error, digest(state)))
        response = result_page(not error, digest(state), error)
        clear_cookie(response, COOKIE, PATH)
        return response

    @router.get('/{network_id}/callback')
    def callback(network_id: str, request: Request):
        network = network_of(network_id)
        state, browser = request.query_params.get('state', ''), request.cookies.get(COOKIE, '')
        if not browser or len(state) > 256 or len(browser) > 256:
            return finish(state, 'invalid_state')
        with database.connect() as connection:
            attempt = connection.execute('''SELECT * FROM social_oauth_attempts WHERE state_hash=%s AND browser_hash=%s
                AND session_hash=%s AND network=%s AND expires_at>now() AND flow_status='pending' ''',
                (digest(state), digest(browser), digest(request.cookies.get(SESSION_COOKIE, '')), network.id)).fetchone()
        if not attempt:
            return finish(state, 'invalid_state')
        code = request.query_params.get('code', '')
        if request.query_params.get('error') or not code or len(code) > 4096:
            return finish(state, 'denied')
        app = app_for(apps(), network)
        try:
            verifier = cipher.decrypt(attempt['verifier_encrypted'].encode()).decode()
            granted = exchange(http, network, app, code, redirect(network.id), verifier)
            owner = account(http, network, granted['access'])
        except SocialError as error:
            return finish(state, error.code if error.code in ('no_page', 'no_instagram', 'no_channel') else 'network_unavailable')
        with database.connect() as connection:
            save_connection(connection, cipher, attempt['user_id'], network, owner, granted)
        return finish(state)

    @router.delete('/{network_id}')
    def disconnect(network_id: str, request: Request):
        require_origin(request, settings.origin)
        network = network_of(network_id)
        with database.connect() as connection:
            user = require_user(connection, request)
            connection.execute('DELETE FROM social_connections WHERE user_id=%s AND network=%s', (user['id'], network.id))
        return {'network': row_status(network, None, bool(app_for(apps(), network)))}

    def run(publication_id, user_id, network_id, source, post):
        network = NETWORKS[network_id]
        try:
            with database.connect() as connection:
                set_publication(connection, publication_id, 'publishing')
                row = connection.execute('SELECT * FROM social_connections WHERE user_id=%s AND network=%s',
                                         (user_id, network_id)).fetchone()
                if not row:
                    raise SocialError('not_connected')
                kind, identifier = source
                video = (cloud_video(connection, cloud, cipher, user_id, identifier) if kind == 'estudio'
                         else drive_video(connection, drive, cipher, user_id, identifier))
            access = cipher.decrypt(row['access_encrypted'].encode()).decode()
            if row['refresh_encrypted']:
                fresh = refresh(http, network, app_for(apps(), network),
                                cipher.decrypt(row['refresh_encrypted'].encode()).decode())
                access = fresh['access']
                with database.connect() as connection:
                    save_connection(connection, cipher, user_id, network,
                                    {'id': row['account_id'], 'name': row['account_name']}, fresh)
            result = publish(network_id, access, {'id': row['account_id']}, video,
                             {**post, 'private': row['private_only']}, http=http,
                             public_url=lambda data: public_link(apps(), data))
            with database.connect() as connection:
                set_publication(connection, publication_id, 'published', url=result['url'], external=result['externalId'])
        except SocialError as error:
            with database.connect() as connection:
                if error.code == 'reauthorize':
                    connection.execute("UPDATE social_connections SET status='reauthorize' WHERE user_id=%s AND network=%s",
                                       (user_id, network_id))
                set_publication(connection, publication_id, 'failed', error=error.code)
        except Exception:
            with database.connect() as connection:
                set_publication(connection, publication_id, 'failed', error='publish_failed')

    @router.post('/{network_id}/publications')
    def create(network_id: str, body: PublishBody, request: Request):
        require_origin(request, settings.origin)
        network = network_of(network_id)
        if bool(body.jobId) == bool(body.fileId):
            raise HTTPException(400, detail={'error': 'invalid_request', 'message': 'Elige una sola pieza para publicar.'})
        source = ('estudio', body.jobId) if body.jobId else ('drive', body.fileId)
        with database.connect() as connection:
            user = require_user(connection, request)
            row = connection.execute("SELECT status FROM social_connections WHERE user_id=%s AND network=%s",
                                     (user['id'], network.id)).fetchone()
            if not row or row['status'] != 'connected':
                raise HTTPException(409, detail={'error': 'not_connected', 'message': MESSAGES['not_connected']})
            item = connection.execute('''INSERT INTO social_publications(id,user_id,network,request_id,source_kind,source_id,title,caption)
                VALUES(%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(user_id,network,request_id) DO NOTHING RETURNING *''',
                (uuid4(), user['id'], network.id, body.requestId, *source, body.title, body.caption)).fetchone()
            if not item:  # Mismo clic repetido: nunca se publica dos veces.
                item = connection.execute('SELECT * FROM social_publications WHERE user_id=%s AND network=%s AND request_id=%s',
                                          (user['id'], network.id, body.requestId)).fetchone()
                return {'publication': public_publication(item)}
        spawn(run, {'publication_id': item['id'], 'user_id': user['id'], 'network_id': network.id,
                    'source': source, 'post': {'title': body.title, 'caption': body.caption or body.title}})
        return {'publication': public_publication(item)}

    @router.get('/publications/{publication_id}')
    def publication(publication_id: UUID, request: Request):
        with database.connect() as connection:
            user = require_user(connection, request)
            item = connection.execute('SELECT * FROM social_publications WHERE id=%s AND user_id=%s',
                                      (publication_id, user['id'])).fetchone()
        if not item:
            raise HTTPException(404, detail={'error': 'publication_not_found', 'message': 'No encuentro esa publicación.'})
        return {'publication': public_publication(item)}

    return router
