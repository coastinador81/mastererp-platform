"""Two fresh OAuth proofs, session binding and explicit fenced confirmation; no real IAM calls."""
from contextlib import contextmanager
from dataclasses import replace
from urllib.parse import parse_qs, urlparse
from uuid import uuid4
import time
from conftest import client_for
from test_mastererp_connection import erp, ready, connect, user_id, row as erp_row
from app import identity_link_routes as linking
from app.identity_link_authority import LinkUncertain

BASE = '/api/connections/erp/identity-link'
NATIVE_ENTRY = '/api/auth/mastererp/link-native'


class Authority:
    def __init__(self):
        self.calls = []
        self.linked = False
        self.timeout_once = False

    def ensure_link(self, intent, *, allow_write):
        self.calls.append((intent['google_subject'],intent['cognito_sub'],allow_write))
        if self.linked:
            return
        assert allow_write
        self.linked = True
        if self.timeout_once:
            self.timeout_once = False
            raise LinkUncertain('verification_pending')


@contextmanager
def pilot(environment, erp, monkeypatch, *, connected=False):
    config, google, db = environment
    with client_for(config, google) as legacy:
        ready(legacy,google,db)
        if connected:
            connect(legacy,erp)
        cookies = dict(legacy.cookies)
        owner = user_id(db)
    config = replace(config,identity_linking_user_ids=(str(owner),))
    authority = Authority()
    monkeypatch.setattr(linking,'CognitoLinkAuthority',lambda _: authority)
    erp.id_claims.update({'cognito:username':'native-user'})
    with client_for(config,google) as client:
        client.cookies.update(cookies)
        yield client,google,db,authority


def google_step(client, google):
    start = client.post(BASE + '/start',json={'service':'ecommerce'})
    assert start.status_code == 200
    state = google.state
    response = client.get('/api/auth/google/callback',params={'state':state,'code':'test-google'})
    return state,response


def native_step(client, erp, *, auth_time=None):
    entry = client.get(NATIVE_ENTRY)
    assert entry.status_code == 303
    query = parse_qs(urlparse(entry.headers['location']).query)
    assert query['identity_provider'] == ['COGNITO']
    erp.id_claims['auth_time'] = int(time.time()) if auth_time is None else auth_time
    state,code = erp.authorize(entry.headers['location'])
    return client.get('/api/auth/mastererp/callback',params={'state':state,'code':code})


def complete_proofs(client, google, erp):
    _,response = google_step(client,google)
    assert urlparse(response.headers['location']).path == '/logout'
    assert parse_qs(urlparse(response.headers['location']).query)['logout_uri'][0].endswith(NATIVE_ENTRY)
    assert native_step(client,erp).status_code == 303
    result = client.get(BASE).json()
    assert result['status'] == 'ready', result
    return result


def test_proofs_do_not_link_until_confirmation_and_preserve_the_existing_subject(environment, erp, monkeypatch):
    with pilot(environment,erp,monkeypatch,connected=True) as (client,google,db,authority):
        previous = erp_row(db)
        result = complete_proofs(client,google,erp)
        assert authority.calls == []
        assert client.get('/api/auth/session').json()['authenticated']
        assert 'google_subject' not in result and 'cognito_sub' not in result
        confirmed = client.post(BASE+'/confirm',json={'attemptId':result['attemptId']})
        assert confirmed.json()['status'] == 'linked'
        assert erp_row(db)['cognito_sub'] == previous['cognito_sub']
        assert len(authority.calls) == 1
        client.post(BASE+'/confirm',json={'attemptId':result['attemptId']})
        assert len(authority.calls) == 1


def test_wrong_google_account_cannot_reach_native_or_iam(environment, erp, monkeypatch):
    with pilot(environment,erp,monkeypatch) as (client,google,db,authority):
        google.subject = 'another-google-account'
        google_step(client,google)
        result = client.get(BASE).json()
        assert result['status'] == 'failed' and result['error'] == 'wrong_google_account'
        assert authority.calls == [] and erp_row(db) is None


def test_wrong_native_account_does_not_overwrite_an_existing_connection(environment, erp, monkeypatch):
    with pilot(environment,erp,monkeypatch,connected=True) as (client,google,db,authority):
        previous = erp_row(db)
        google_step(client,google)
        erp.sub = 'another-cognito-account'
        native_step(client,erp)
        assert client.get(BASE).json()['status'] == 'failed'
        assert erp_row(db)['refresh_encrypted'] == previous['refresh_encrypted']
        assert authority.calls == []


def test_user_without_erp_access_does_not_gain_membership_or_iam_link(environment, erp, monkeypatch):
    with pilot(environment,erp,monkeypatch) as (client,google,db,authority):
        google_step(client,google)
        erp.spaces = []
        native_step(client,erp)
        result = client.get(BASE).json()
        assert result['status'] == 'failed' and result['error'] == 'no_erp_access'
        assert erp_row(db) is None and authority.calls == []


def test_non_pilot_and_csrf_are_rejected(environment, erp):
    config,google,db = environment
    with client_for(config,google) as client:
        ready(client,google,db)
        assert client.post(BASE+'/start',json={}).status_code == 403
        assert client.get(BASE).status_code == 403
        assert client.post(BASE+'/confirm',json={'attemptId':str(uuid4())}).status_code == 403
        assert client.post(BASE+'/start',json={},headers={'Origin':'https://other.example.test'}).status_code == 403


def test_cookie_session_binding_and_callback_replay(environment, erp, monkeypatch):
    with pilot(environment,erp,monkeypatch) as (client,google,db,authority):
        start = client.post(BASE+'/start',json={})
        assert start.status_code == 200
        state = google.state
        browser = client.cookies.get(linking.COOKIE)
        cookie_options = {'domain':urlparse(str(client.base_url)).hostname,'path':'/api/auth'}
        client.cookies.set(linking.COOKIE,'wrong-browser',**cookie_options)
        client.get('/api/auth/google/callback',params={'state':state,'code':'test'})
        assert client.get(BASE).json()['status'] == 'google'
        client.cookies.set(linking.COOKIE,browser,**cookie_options)
        client.get('/api/auth/google/callback',params={'state':state,'code':'test'})
        assert client.get(BASE).json()['status'] == 'native'
        client.get('/api/auth/google/callback',params={'state':state,'code':'replay'})
        assert client.get(BASE).json()['status'] == 'native' and authority.calls == []


def test_timeout_is_reconciled_before_repeating_and_blocks_account_deletion(environment, erp, monkeypatch):
    from app.account_deletion_data import blockers
    with pilot(environment,erp,monkeypatch) as (client,google,db,authority):
        result = complete_proofs(client,google,erp)
        authority.timeout_once = True
        response = client.post(BASE+'/confirm',json={'attemptId':result['attemptId']})
        assert response.status_code == 202 and response.json()['status'] == 'uncertain'
        with db.connect() as c:
            assert any(item['code'] == 'identity_link' for item in blockers(c,user_id(db)))
        assert client.post(BASE+'/cancel',json={'attemptId':result['attemptId']}).status_code == 409
        confirmed = client.post(BASE+'/confirm',json={'attemptId':result['attemptId']})
        assert confirmed.json()['status'] == 'linked'
        assert len(authority.calls) == 2 and authority.linked


def test_expired_ready_proof_cannot_call_iam(environment, erp, monkeypatch):
    with pilot(environment,erp,monkeypatch) as (client,google,db,authority):
        result = complete_proofs(client,google,erp)
        with db.connect() as c:
            c.execute('''UPDATE erp_identity_link_attempts SET created_at=now()-interval '20 minutes',
                expires_at=now()-interval '10 minutes' WHERE id=%s''', (result['attemptId'],))
        assert client.post(BASE+'/confirm',json={'attemptId':result['attemptId']}).status_code == 409
        assert authority.calls == []


def test_cancel_ready_proof_never_calls_iam_and_preserves_authorized_erp_connection(environment, erp, monkeypatch):
    with pilot(environment,erp,monkeypatch) as (client,google,db,authority):
        result = complete_proofs(client,google,erp)
        assert client.post(BASE+'/cancel',json={'attemptId':result['attemptId']}).json()['status'] == 'cancelled'
        assert client.post(BASE+'/confirm',json={'attemptId':result['attemptId']}).status_code == 409
        assert erp_row(db)['status'] == 'connected' and authority.calls == []


def test_active_lease_prevents_a_second_remote_operation(environment, erp, monkeypatch):
    with pilot(environment,erp,monkeypatch) as (client,google,db,authority):
        result = complete_proofs(client,google,erp)
        with db.connect() as c:
            c.execute('''UPDATE erp_identity_link_attempts SET status='applying',lease_token=%s,
                lease_until=now()+interval '45 seconds' WHERE id=%s''', (uuid4(),result['attemptId']))
        response = client.post(BASE+'/confirm',json={'attemptId':result['attemptId']})
        assert response.json()['status'] == 'applying' and authority.calls == []


def test_stale_native_sso_is_rejected_even_if_hosted_ui_ignores_prompt(environment, erp, monkeypatch):
    with pilot(environment,erp,monkeypatch) as (client,google,db,authority):
        google_step(client,google)
        native_step(client,erp,auth_time=int(time.time())-3600)
        assert client.get(BASE).json()['status'] == 'failed'
        assert authority.calls == [] and erp_row(db) is None


def test_another_session_cannot_confirm_an_attempt_even_for_the_same_user(environment, erp, monkeypatch):
    from conftest import login
    with pilot(environment,erp,monkeypatch) as (client,google,db,authority):
        result = complete_proofs(client,google,erp)
        config = replace(environment[0],identity_linking_user_ids=(str(user_id(db)),))
        with client_for(config,google) as other:
            login(other,google)
            assert other.get(BASE).json()['status'] == 'idle'
            assert other.post(BASE+'/confirm',json={'attemptId':result['attemptId']}).status_code == 409
        assert authority.calls == []
