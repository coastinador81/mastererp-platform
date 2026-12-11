from datetime import datetime, timedelta, timezone
import logging
from typing import Literal
from uuid import uuid4
from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, HTTPException, Request, Response
from urllib.parse import parse_qs, urlencode
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel, ConfigDict, Field
from .onboarding import onboarding_state
from .cognito_login import CognitoGoogleLogin
from .mastererp_types import ErpError
from . import mastererp_store
from .security import (SESSION_COOKIE, OAUTH_COOKIE, digest, random_token,
                       require_origin, set_cookie, clear_cookie, limit_start)

logger = logging.getLogger(__name__)
ONE_TAP = 'onetap_'
EMAIL_STATE = 'cognito_email_'
LOGOUT_COOKIE = 'uonify_cognito_logout'
LOGOUT_PATH = '/api/auth/cognito/logout'


class StartBody(BaseModel):
    model_config = ConfigDict(extra='forbid')
    returnTo: str = Field(max_length=512)


class LogoutBody(BaseModel):
    model_config = ConfigDict(extra='forbid')
    scope: Literal['this', 'all']


def routes(settings, database, google, cloud_callback=None, drive_callback=None):
    router = APIRouter(prefix='/api/auth')
    cipher = Fernet(settings.encryption_key)
    federated = settings.login_provider == 'cognito_google'
    login = CognitoGoogleLogin(settings) if federated else google
    # La sesión de Uonify no depende de los tokens de Cognito: el refresh del ERP lo custodia
    # mastererp_store y se renueva aparte. Mismo plazo deslizante en ambos modos.
    session_seconds = settings.session_seconds
    session_max_seconds = max(settings.session_max_seconds, session_seconds)
    # One Tap entrega un ID token de Google directo: solo con el login Google propio, nunca con Cognito.
    one_tap = not federated and bool(settings.google_client_id)

    @router.get('/config')
    def config():
        return {'provider': 'google', 'mode': 'redirect', 'providers': ['google','email'] if federated else ['google'],
                'emailMode': 'redirect' if federated else 'code',
                'onboardingStage': 'profile', 'ready': settings.google_ready, 'oneTap': one_tap}

    def one_tap_origin(request):
        # Petición del navegador desde la app o la web pública (mismo sitio). Sin Origin solo vale same-origin.
        origin = request.headers.get('origin')
        if origin is None:
            return settings.origin if request.headers.get('sec-fetch-site') == 'same-origin' else None
        return origin if origin in settings.one_tap_origins else None

    @router.get('/google/one-tap/start')
    def one_tap_start(request: Request):
        origin = one_tap_origin(request)
        if not origin or request.headers.get('sec-fetch-mode') == 'navigate':
            raise HTTPException(403, detail={'error': 'invalid_origin', 'message': 'La petición no procede de Uonify.'})
        if current_user_id(request):
            body, browser = {'enabled': False, 'authenticated': True}, None
        elif not one_tap:
            body, browser = {'enabled': False}, None
        else:
            limit_start(database, request, 'one-tap:', 120)
            state, browser, nonce = ONE_TAP + random_token(), random_token(), random_token()
            expires = datetime.now(timezone.utc) + timedelta(minutes=10)
            with database.connect() as connection:
                connection.execute('DELETE FROM oauth_attempts WHERE expires_at < now() OR browser_hash=%s',
                                   (digest(request.cookies.get(OAUTH_COOKIE, '')),))
                connection.execute('INSERT INTO oauth_attempts VALUES (%s,%s,%s,%s,%s)',
                                   (digest(state), digest(browser), nonce, cipher.encrypt(b'').decode(), expires))
            body = {'enabled': True, 'clientId': settings.google_client_id, 'nonce': nonce, 'state': state}
        response = JSONResponse(body)
        if browser:
            set_cookie(response, OAUTH_COOKIE, browser, 600, '/api/auth')
        if origin != settings.origin:
            response.headers['Access-Control-Allow-Origin'] = origin
            response.headers['Access-Control-Allow-Credentials'] = 'true'
        response.headers['Vary'] = 'Origin'
        return response

    @router.post('/google/one-tap')
    async def one_tap_login(request: Request):
        # Envío de formulario de nivel superior desde la página donde Google mostró One Tap.
        if not one_tap_origin(request) or request.headers.get('origin') is None:
            raise HTTPException(403, detail={'error': 'invalid_origin', 'message': 'La petición no procede de Uonify.'})
        if request.headers.get('sec-fetch-site', 'same-origin') not in ('same-origin', 'same-site') \
                or request.headers.get('sec-fetch-mode', 'navigate') != 'navigate' \
                or request.headers.get('sec-fetch-dest', 'document') != 'document':
            raise HTTPException(400, detail={'error': 'invalid_request', 'message': 'Entra desde la web de Uonify.'})
        if not one_tap:
            return failed('google_not_configured')
        raw = await request.body()
        form = parse_qs(raw.decode('utf-8', 'replace'), max_num_fields=4) if len(raw) <= 8192 else {}
        credential, state = (form.get('credential') or [''])[0], (form.get('state') or [''])[0]
        browser = request.cookies.get(OAUTH_COOKIE, '')
        if not state.startswith(ONE_TAP) or not browser or len(state) > 256 or len(browser) > 256 \
                or not credential or len(credential) > 4096:
            return failed('invalid_state')
        with database.connect() as connection:
            attempt = connection.execute('''DELETE FROM oauth_attempts WHERE state_hash=%s
                AND browser_hash=%s AND expires_at>now() RETURNING nonce''', (digest(state), digest(browser))).fetchone()
        if not attempt:
            return failed('invalid_state')
        try:
            identity = google.one_tap_identity(credential, attempt['nonce'])
        except Exception:
            # No imprimir el token ni información personal.
            return failed('provider_error')
        return signed_in(request, identity)

    @router.post('/google/start')
    def start(body: StartBody, request: Request):
        require_origin(request, settings.origin)
        if body.returnTo != settings.return_url:
            raise HTTPException(400, detail={'error': 'invalid_return_to', 'message': 'Dirección de vuelta no válida.'})
        if not settings.google_ready:
            raise HTTPException(503, detail={'error': 'google_not_configured', 'message': 'El acceso con Google aún no está disponible. Inténtalo más tarde.'})
        authUrl, browser = begin(request)
        response = JSONResponse({'authUrl': authUrl})
        set_cookie(response, OAUTH_COOKIE, browser, 600, '/api/auth')
        return response

    @router.get('/google/entrar')
    def enter(request: Request):
        # Entrada desde la web pública (uonify.com / dev.uonify.com), como claude.com → claude.ai.
        # Solo navegación de nivel superior: nada de iframes ni peticiones en segundo plano.
        if request.headers.get('sec-fetch-mode', 'navigate') != 'navigate' or request.headers.get('sec-fetch-dest', 'document') != 'document':
            raise HTTPException(400, detail={'error': 'invalid_request', 'message': 'Entra desde la web de Uonify.'})
        if current_user_id(request):
            return RedirectResponse(settings.return_url, status_code=303)
        if not settings.google_ready:
            return failed('google_not_configured')
        authUrl, browser = begin(request)
        response = RedirectResponse(authUrl, status_code=303)
        set_cookie(response, OAUTH_COOKIE, browser, 600, '/api/auth')
        return response

    @router.get('/email/entrar')
    def enter_email(request: Request):
        if (request.headers.get('sec-fetch-mode','navigate') != 'navigate'
                or request.headers.get('sec-fetch-dest','document') != 'document'):
            raise HTTPException(400,detail={'error':'invalid_request'})
        if not federated:
            raise HTTPException(503,detail={'error':'central_login_unavailable'})
        auth_url, browser = begin(request,provider='COGNITO')
        response = RedirectResponse(auth_url,status_code=303)
        set_cookie(response,OAUTH_COOKIE,browser,600,'/api/auth')
        return response

    def begin(request, *, provider='Google'):
        limit_start(database, request)
        state, browser, nonce, verifier = [random_token() for _ in range(4)]
        if federated:
            state = (EMAIL_STATE if provider == 'COGNITO' else 'cognito_login_') + state
        expires = datetime.now(timezone.utc) + timedelta(minutes=10)
        previous = request.cookies.get(OAUTH_COOKIE, '')
        with database.connect() as connection:
            connection.execute('DELETE FROM oauth_attempts WHERE expires_at < now() OR browser_hash=%s', (digest(previous),))
            connection.execute('INSERT INTO oauth_attempts VALUES (%s,%s,%s,%s,%s)',
                               (digest(state), digest(browser), nonce, cipher.encrypt(verifier.encode()).decode(), expires))
        url = login.authorization_url(state,nonce,verifier,provider=provider) if federated else login.authorization_url(state,nonce,verifier)
        return url, browser

    def current_user_id(request):
        token = request.cookies.get(SESSION_COOKIE, '')
        if not token or len(token) > 256:
            return None
        with database.connect() as connection:
            row = connection.execute('SELECT user_id FROM sessions WHERE token_hash=%s AND expires_at>now()',
                                     (digest(token),)).fetchone()
        return row['user_id'] if row else None

    @router.get('/google/callback')
    @router.get('/cognito/callback')
    def callback(request: Request):
        if drive_callback and request.query_params.get('state', '').startswith('drive_'):
            return drive_callback(request)
        if cloud_callback and request.query_params.get('state', '').startswith('cloud_'):
            return cloud_callback(request)
        query = request.query_params
        state, browser = query.get('state', ''), request.cookies.get(OAUTH_COOKIE, '')
        if not state or not browser or len(state) > 256 or len(browser) > 256:
            return failed('invalid_state')
        with database.connect() as connection:
            attempt = connection.execute('''DELETE FROM oauth_attempts WHERE state_hash=%s
                AND browser_hash=%s AND expires_at>now() RETURNING *''', (digest(state), digest(browser))).fetchone()
        if not attempt:
            return failed('invalid_state')
        if (state.startswith(('cognito_login_',EMAIL_STATE)) != federated or state.startswith(ONE_TAP)
                or federated and request.url.path != '/api/auth/cognito/callback'):
            return failed('invalid_state')
        if query.get('error'):
            return failed('access_denied' if query['error'] == 'access_denied' else 'provider_error')
        code = query.get('code', '')
        if not code or len(code) > 4096:
            return failed('provider_error')
        try:
            verifier = cipher.decrypt(attempt['verifier_encrypted'].encode()).decode()
            identity = (login.identity(code,attempt['nonce'],verifier,
                        provider='COGNITO' if state.startswith(EMAIL_STATE) else 'Google') if federated
                        else login.identity(code,attempt['nonce'],verifier))
        except Exception:
            # No imprimir respuestas de Google, códigos, tokens ni información personal.
            return failed('provider_error')
        return signed_in(request, identity)

    def signed_in(request, identity):
        token = random_token()
        expires = datetime.now(timezone.utc) + timedelta(seconds=session_seconds)
        try:
            user_id = save_session(request, identity, token, expires)
        except Exception as error:
            logger.warning('login_persist_failed provider=%s code=%s', settings.login_provider,
                           error.code if isinstance(error, ErpError) else 'storage_unavailable')
            if federated:
                login.discard(identity)
                if isinstance(error, ErpError) and error.code == 'erp_changed':
                    return failed('account_link_required')
            return failed('provider_error')
        if federated:
            logger.info('login_success provider=cognito_google ref=%s', mastererp_store.opaque(user_id))
        response = RedirectResponse(settings.return_url, status_code=303)
        clear_cookie(response, OAUTH_COOKIE, '/api/auth')
        set_cookie(response, SESSION_COOKIE, token, session_seconds)
        return response

    def save_session(request, identity, token, expires):
        with database.connect() as connection:
            # La identidad es sub de Google. Nunca se fusionan cuentas por correo.
            if federated:
                user = login.persist(connection, cipher, identity)
            else:
                user = connection.execute('''INSERT INTO users (id,google_subject,email,display_name)
                VALUES (%s,%s,%s,%s) ON CONFLICT (google_subject) DO UPDATE
                SET email=CASE WHEN users.deletion_requested_at IS NULL THEN excluded.email ELSE users.email END,
                display_name=CASE WHEN users.deletion_requested_at IS NULL THEN excluded.display_name ELSE users.display_name END,
                updated_at=CASE WHEN users.deletion_requested_at IS NULL THEN now() ELSE users.updated_at END RETURNING id''',
                (uuid4(), identity['sub'], identity['email'], identity['name'])).fetchone()
            previous = request.cookies.get(SESSION_COOKIE, '')
            connection.execute('DELETE FROM sessions WHERE token_hash=%s OR expires_at<now()', (digest(previous),))
            connection.execute('INSERT INTO sessions(token_hash,user_id,expires_at,auth_provider) VALUES (%s,%s,%s,%s)',
                               (digest(token), user['id'], expires, identity.auth_provider if federated else 'google'))
        return user['id']

    def failed(error):
        response = RedirectResponse(settings.return_url + '&error=' + error, status_code=303)
        clear_cookie(response, OAUTH_COOKIE, '/api/auth')
        return response

    @router.get('/session')
    def session(request: Request, response: Response):
        token = request.cookies.get(SESSION_COOKIE, '')
        if not token or len(token) > 256:
            return {'authenticated': False}
        with database.connect() as connection:
            user = connection.execute('''SELECT users.*,sessions.auth_provider AS session_auth_provider FROM users JOIN sessions ON users.id=sessions.user_id
                WHERE token_hash=%s AND expires_at>now()''', (digest(token),)).fetchone()
            progress = onboarding_state(connection, user) if user else None
        if not user:
            gone = JSONResponse({'authenticated': False})
            clear_cookie(gone, SESSION_COOKIE)
            return gone
        provider = user['session_auth_provider']
        remaining = slide(token)
        if remaining:
            set_cookie(response, SESSION_COOKIE, token, remaining)
        return {'authenticated': True, 'email': user['email'],
                'accountDeletionPending': bool(user.get('deletion_requested_at')),
                'account': {'email': user['email'], 'provider': provider},
                'identity': {'provider': provider, 'email': user['email'], 'name': user['display_name']},
                **progress, 'chatgptPlan': {'status': 'not_connected'}}

    def slide(token):
        """Renueva en silencio la sesión mientras el usuario vuelve: el plazo cuenta desde la última
        visita, nunca más allá del tope absoluto desde que se inició. El valor de la cookie no cambia
        (otros flujos en curso se atan a su huella); la revocación sigue siendo borrar la fila."""
        with database.connect() as connection:
            row = connection.execute('''UPDATE sessions
                SET expires_at=LEAST(now()+make_interval(secs=>%s), created_at+make_interval(secs=>%s))
                WHERE token_hash=%s AND expires_at>now()
                RETURNING GREATEST(0, floor(extract(epoch FROM expires_at-now())))::bigint AS remaining''',
                (session_seconds, session_max_seconds, digest(token))).fetchone()
        return int(row['remaining']) if row else 0

    @router.post('/logout')
    def logout(request: Request, body: LogoutBody | None = None):
        require_origin(request, settings.origin)
        # «this» cierra solo este navegador; «all», todos. Sin cuerpo se conserva el comportamiento
        # anterior de cada modo (Cognito: todos; Google: este).
        scope = body.scope if body else ('all' if federated else 'this')
        refresh = None
        with database.connect() as connection:
            session_hash = digest(request.cookies.get(SESSION_COOKIE, ''))
            session = connection.execute('SELECT user_id FROM sessions WHERE token_hash=%s AND expires_at>now()',
                                         (session_hash,)).fetchone()
            if session:
                connection.execute('SELECT id FROM users WHERE id=%s FOR UPDATE', (session['user_id'],))
                if scope == 'all':
                    connection.execute('DELETE FROM sessions WHERE user_id=%s', (session['user_id'],))
                else:
                    connection.execute('DELETE FROM sessions WHERE token_hash=%s', (session_hash,))
                # La credencial del ERP es de la cuenta: se borra y revoca cuando ya no queda
                # ninguna sesión abierta en ningún navegador.
                others = connection.execute('SELECT 1 FROM sessions WHERE user_id=%s AND expires_at>now() LIMIT 1',
                                            (session['user_id'],)).fetchone()
                if federated and not others:
                    refresh = mastererp_store.remove(connection, session['user_id'])
            else:
                connection.execute('DELETE FROM sessions WHERE token_hash=%s', (session_hash,))
            connection.execute('DELETE FROM oauth_attempts WHERE browser_hash=%s', (digest(request.cookies.get(OAUTH_COOKIE, '')),))
        if refresh:
            login.revoke_encrypted(cipher, refresh)
        response = JSONResponse({'ok': True, **({'logoutUrl':LOGOUT_PATH} if federated else {})})
        if federated:
            set_cookie(response,LOGOUT_COOKIE,cipher.encrypt(b'cognito-logout-v1').decode(),60,'/api/auth')
        clear_cookie(response, SESSION_COOKIE)
        clear_cookie(response, OAUTH_COOKIE, '/api/auth')
        return response

    @router.get('/cognito/logout')
    def cognito_logout(request: Request):
        destination = settings.origin + '/'
        try:
            value = request.cookies.get(LOGOUT_COOKIE,'')
            if federated and value and len(value) <= 512 and cipher.decrypt(value.encode(),ttl=60) == b'cognito-logout-v1':
                destination = login.config.hosted_ui + '/logout?' + urlencode({
                    'client_id':login.config.client_id,'logout_uri':settings.origin+'/'})
        except (InvalidToken,ValueError):
            pass
        response = RedirectResponse(destination,status_code=303)
        clear_cookie(response,LOGOUT_COOKIE,'/api/auth')
        return response

    return router
