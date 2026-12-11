"""Explicit two-provider proof and confirmation. No AWS operation runs in a SQL transaction."""
import logging
from datetime import datetime, timezone
from urllib.parse import urlencode, urlsplit, parse_qsl
from uuid import UUID
from cryptography.fernet import Fernet
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, RedirectResponse
from typing import Literal
from psycopg.errors import UniqueViolation
from pydantic import Field
from .onboarding import StrictBody
from .google_drive_oauth import entitled
from .security import require_origin, limit_start, random_token, set_cookie, clear_cookie, digest
from .mastererp_config import load_mastererp_config
from .mastererp_oauth import resolve_context
from . import mastererp_cognito as cognito, mastererp_store as erp, mastererp_api as api
from . import identity_link_store as ledger
from .identity_link_authority import CognitoLinkAuthority, LinkConflict, LinkUncertain

logger = logging.getLogger(__name__)
BASE = '/api/connections/erp/identity-link'
COOKIE = 'uonify_identity_link'
NATIVE_ENTRY = '/api/auth/mastererp/link-native'


class StartBody(StrictBody):
    service: Literal['erp', 'ecommerce'] = 'ecommerce'


class AttemptBody(StrictBody):
    # JSON carries UUIDs as strings; retain UUID validation and forbid extra fields.
    attemptId: UUID = Field(strict=False)


def routes(settings, database, google, authority=None):
    router = APIRouter()
    config = load_mastererp_config()
    cipher = Fernet(settings.encryption_key)

    def admitted(connection, request):
        user = entitled(connection, request)
        if settings.login_provider == 'cognito_google' or str(user['id']) not in settings.identity_linking_user_ids:
            ledger.reject('identity_link_disabled', 403)
        return user

    def back(row=None):
        service = row['service'] if row else 'ecommerce'
        response = RedirectResponse(settings.origin + '/espacio?service=' + service, status_code=303)
        clear_cookie(response, COOKIE, '/api/auth')
        return response

    @router.get(BASE)
    def status(request: Request):
        with database.connect() as connection:
            user = admitted(connection, request)
            return ledger.public(ledger.load(connection, user, request))

    @router.post(BASE + '/start')
    def start(request: Request, body: StartBody = StartBody()):
        require_origin(request, settings.origin)
        limit_start(database, request)
        browser, nonce, verifier = random_token(), random_token(), random_token()
        state = 'identity_link_google_' + random_token()
        with database.connect() as connection:
            user = admitted(connection, request)
            ledger.start(connection,user,request,config,browser,body.service,state,nonce,
                         cipher.encrypt(verifier.encode()).decode())
        response = JSONResponse({'authUrl': google.authorization_url(state, nonce, verifier)})
        set_cookie(response, COOKIE, browser, 600, '/api/auth')
        return response

    @router.get(NATIVE_ENTRY)
    def native_entry(request: Request):
        if (request.headers.get('sec-fetch-mode', 'navigate') != 'navigate'
                or request.headers.get('sec-fetch-dest', 'document') != 'document'):
            ledger.reject('identity_link_conflict', 400)
        state = 'identity_link_native_' + random_token()
        nonce, verifier = random_token(), random_token()
        with database.connect() as connection:
            user = admitted(connection, request)
            row = ledger.load(connection, user, request, lock=True)
            if (not ledger.fresh(row) or row['status'] != 'native' or row['state_hash'] is not None
                    or row['browser_hash'] != digest(request.cookies.get(COOKIE, ''))):
                return back(row)
            connection.execute('''UPDATE erp_identity_link_attempts SET state_hash=%s,nonce=%s,
                verifier_encrypted=%s,updated_at=now() WHERE id=%s''',
                (digest(state),nonce,cipher.encrypt(verifier.encode()).decode(),row['id']))
        url = cognito.authorization_url(config, settings.origin, state, nonce, verifier, identity_provider='COGNITO')
        parts = urlsplit(url)
        url = parts._replace(query=urlencode([*parse_qsl(parts.query), ('prompt','login')])).geturl()
        return RedirectResponse(url, status_code=303)

    def google_proof(request, row):
        verifier = cipher.decrypt(row['verifier_encrypted'].encode()).decode()
        identity = google.identity(request.query_params['code'], row['nonce'], verifier)
        if identity['sub'] != row['google_subject']:
            raise LinkConflict('wrong_google_account')
        with database.connect() as connection:
            user = admitted(connection, request)
            active = ledger.load(connection,user,request,attempt_id=row['id'],lock=True)
            if not ledger.fresh(active) or active['status'] != 'google' or active['state_hash'] is not None:
                ledger.reject('identity_link_expired')
            connection.execute('''UPDATE erp_identity_link_attempts SET status='native',google_verified_at=now(),
                nonce=NULL,verifier_encrypted=NULL,updated_at=now() WHERE id=%s''', (row['id'],))
        # Clear Hosted UI SSO before local-password proof, including classic UI
        # where prompt=login alone is ignored. Uonify's own session stays open.
        url = config.hosted_ui + '/logout?' + urlencode({
            'client_id': config.client_id, 'logout_uri': settings.origin + NATIVE_ENTRY})
        return RedirectResponse(url, status_code=303)

    def native_proof(request, row):
        tokens = cognito.exchange(config, settings.origin, request.query_params['code'],
                                  cipher.decrypt(row['verifier_encrypted'].encode()).decode())
        try:
            claims = cognito.validated_id_claims(config, tokens['id_token'], row['nonce'])
            access = cognito.check_access_token(config, tokens['access_token'])
            username, auth_time = claims.get('cognito:username'), claims.get('auth_time')
            if (access['sub'] != claims['sub'] or not isinstance(username,str) or not 0 < len(username) <= 128
                    or username.lower().startswith('google_') or type(auth_time) is not int
                    or auth_time < row['created_at'].timestamp() - 5
                    or auth_time > datetime.now(timezone.utc).timestamp() + 5
                    or row['expected_cognito_sub'] and claims['sub'] != row['expected_cognito_sub']):
                raise LinkConflict('native_account_required')
            with cognito.http_client() as http:
                directory = api.spaces(config,tokens['access_token'],client=http)
                if not directory['spaces']:
                    raise LinkConflict('no_erp_access')
                selection = resolve_context(tokens['access_token'], None,
                    lambda token, tenant=None: directory if tenant is None else api.spaces(config,token,tenant,client=http))
            with database.connect() as connection:
                user = admitted(connection, request)
                active = ledger.load(connection,user,request,attempt_id=row['id'],lock=True)
                if not ledger.fresh(active) or active['status'] != 'native' or active['state_hash'] is not None:
                    ledger.reject('identity_link_expired')
                current = erp.load(connection, user['id'])
                result = erp.save(connection,user['id'],config.issuer,
                    {'sub':claims['sub'],'email':claims.get('email','')},
                    cipher.encrypt(tokens['refresh_token'].encode()).decode(),access['scope'],selection[0],
                    current['tenant_id'] if current else selection[1],current['company_id'] if current else selection[2])
                if result != 'connected':
                    raise LinkConflict('identity_changed')
                connection.execute('''UPDATE erp_identity_link_attempts SET status='ready',cognito_sub=%s,
                    cognito_username=%s,cognito_email=%s,native_verified_at=now(),nonce=NULL,
                    verifier_encrypted=NULL,updated_at=now() WHERE id=%s''',
                    (claims['sub'],username,claims.get('email',''),row['id']))
        except Exception:
            cognito.revoke(config,tokens['refresh_token'])
            raise
        return back(row)

    def callback(request, stage):
        row = None
        try:
            state, browser = request.query_params.get('state',''), request.cookies.get(COOKIE,'')
            if not state or not browser or len(state) > 256 or len(browser) > 256:
                return back()
            with database.connect() as connection:
                user = admitted(connection, request)
                row = ledger.consume(connection,user,request,state,browser,stage)
            if not row:
                return back()
            if row['cognito_issuer'] != config.issuer:
                raise LinkConflict('identity_changed')
            code = request.query_params.get('code','')
            if request.query_params.get('error') or not code or len(code) > 4096:
                raise LinkConflict('verification_cancelled')
            return google_proof(request,row) if stage == 'google' else native_proof(request,row)
        except Exception as error:
            code = str(error) if isinstance(error,LinkConflict) else 'verification_failed'
            logger.warning('identity_link_callback_failed stage=%s code=%s', stage, code)
            if row:
                with database.connect() as connection:
                    ledger.fail(connection,row['id'],code)
            return back(row)

    @router.post(BASE + '/confirm')
    def confirm(request: Request, body: AttemptBody):
        require_origin(request, settings.origin)
        try:
            with database.connect() as connection:
                user = admitted(connection,request)
                row, lease = ledger.reserve(connection,user,request,body.attemptId)
        except UniqueViolation:
            ledger.reject()
        if lease is None:
            return ledger.public(row)
        outcome, code = 'linked', None
        try:
            executor = authority if authority is not None else CognitoLinkAuthority(config)
            executor.ensure_link(row, allow_write=ledger.fresh(row))
        except LinkConflict as error:
            outcome, code = 'failed', str(error)
        except LinkUncertain:
            outcome, code = 'uncertain', 'verification_pending'
        except Exception:
            outcome, code = 'uncertain', 'verification_pending'
        with database.connect() as connection:
            ledger.finish(connection,row['id'],lease,outcome,code)
            updated = connection.execute('SELECT * FROM erp_identity_link_attempts WHERE id=%s', (row['id'],)).fetchone()
        logger.info('identity_link_result ref=%s status=%s', erp.opaque(row['id']), outcome)
        return JSONResponse(ledger.public(updated), status_code=202 if outcome == 'uncertain' else 200)

    @router.post(BASE + '/cancel')
    def cancel(request: Request, body: AttemptBody):
        require_origin(request, settings.origin)
        with database.connect() as connection:
            user = admitted(connection,request)
            row = ledger.load(connection,user,request,attempt_id=body.attemptId,lock=True)
            if row and row['status'] in ('applying','uncertain'):
                ledger.reject()
            if row and row['status'] == 'linked':
                return ledger.public(row)
            if row and row['status'] in ('google','native','ready'):
                connection.execute('''UPDATE erp_identity_link_attempts SET status='cancelled',state_hash=NULL,
                    nonce=NULL,verifier_encrypted=NULL,updated_at=now() WHERE id=%s''', (row['id'],))
        return {'status':'cancelled'}

    return router, callback
