"""Unified login against the existing disposable-DB and signed Cognito fixtures.

No IAM calls, account linking, production database or real token requests.
"""
from dataclasses import replace
from urllib.parse import parse_qs, urlparse
from uuid import uuid4
import pytest
from psycopg.errors import UniqueViolation
from conftest import client_for, login
from test_mastererp_connection import erp, ready, connect, row, user_id, TENANT, COMPANY
from app.cognito_login import google_subject
from app.mastererp_types import ErpError
from app.security import SESSION_COOKIE


def federated(erp, google):
    erp.id_claims = {'email_verified': True, 'identities': [
        {'providerName': 'Google', 'providerType': 'Google', 'userId': google.subject},
    ]}


def enter(client, erp):
    response = client.post('/api/auth/google/start', json={
        'returnTo': str(client.base_url).rstrip('/') + '/?auth=return',
    })
    assert response.status_code == 200
    url = response.json()['authUrl']
    query = parse_qs(urlparse(url).query)
    assert query['identity_provider'] == ['Google']
    assert 'profile' in query['scope'][0].split()
    assert query['code_challenge_method'] == ['S256']
    assert query['redirect_uri'][0].endswith('/api/auth/cognito/callback')
    state, code = erp.authorize(url)
    return client.get('/api/auth/cognito/callback', params={'state': state, 'code': code})


def test_preserves_user_and_connection_and_closes_all_uonify_sessions(environment, erp):
    config, google, db = environment
    with client_for(config, google) as legacy:
        ready(legacy, google, db)
        connect(legacy, erp)
        owner, previous = user_id(db), row(db)
        old_session = legacy.cookies.get(SESSION_COOKIE)
    federated(erp, google)
    with client_for(replace(config, login_provider='cognito_google'), google) as client:
        response = enter(client, erp)
        assert response.status_code == 303 and response.headers['location'] == config.return_url
        assert client.get('/api/auth/session').json()['authenticated']
        assert user_id(db) == owner and row(db)['cognito_sub'] == previous['cognito_sub']
        assert (str(row(db)['tenant_id']), str(row(db)['company_id'])) == (TENANT, COMPANY)
        assert client.get('/api/connections/erp').json()['connection']['status'] == 'connected'
        with db.connect() as c:
            assert c.execute('SELECT count(*) n FROM users').fetchone()['n'] == 1
        assert client.post('/api/auth/logout', json={'scope': 'all'}).status_code == 200
        assert row(db) is None and erp.revoked
        with db.connect() as c:
            assert c.execute('SELECT count(*) n FROM sessions').fetchone()['n'] == 0
        assert old_session and not client.get('/api/auth/session').json()['authenticated']


def test_rejects_changed_cognito_identity_without_overwriting_existing_binding(environment, erp):
    config, google, db = environment
    with client_for(config, google) as legacy:
        ready(legacy, google, db)
        connect(legacy, erp)
        before = row(db)
    federated(erp, google)
    erp.sub = 'different-cognito-sub'
    with client_for(replace(config, login_provider='cognito_google'), google) as client:
        response = enter(client, erp)
        assert 'account_link_required' in response.headers['location']
        assert not client.cookies.get(SESSION_COOKIE)
        assert row(db)['refresh_encrypted'] == before['refresh_encrypted']
        assert row(db)['cognito_sub'] == before['cognito_sub']
        assert erp.revoked


def test_same_email_does_not_merge_distinct_google_subjects(environment, erp):
    config, google, db = environment
    with client_for(config, google) as client:
        login(client, google)
    owner = user_id(db)
    google.subject = 'another-google-subject'
    erp.sub = 'another-cognito-subject'
    federated(erp, google)
    with client_for(replace(config, login_provider='cognito_google'), google) as client:
        assert enter(client, erp).status_code == 303
    with db.connect() as c:
        users = c.execute('SELECT id,google_subject FROM users').fetchall()
    assert len(users) == 2
    assert next(item['id'] for item in users if item['google_subject'] == google.subject) != owner


def test_one_cognito_principal_cannot_bind_to_two_uonify_accounts(environment, erp):
    config, google, db = environment
    with client_for(config, google) as client:
        ready(client, google, db)
        connect(client, erp)
    before = row(db)
    google.subject = 'another-google-subject'
    federated(erp, google)
    with client_for(replace(config, login_provider='cognito_google'), google) as client:
        response = enter(client, erp)
        assert 'account_link_required' in response.headers['location']
        assert not client.cookies.get(SESSION_COOKIE)
    with db.connect() as c:
        assert c.execute('SELECT count(*) n FROM users').fetchone()['n'] == 1
    assert row(db)['refresh_encrypted'] == before['refresh_encrypted']


def test_database_rejects_duplicate_principal_even_outside_the_application(environment, erp):
    config, google, db = environment
    with client_for(config, google) as client:
        ready(client, google, db)
        connect(client, erp)
    with pytest.raises(UniqueViolation):
        with db.connect() as c:
            other = uuid4()
            c.execute('INSERT INTO users(id,google_subject,email) VALUES(%s,%s,%s)',
                      (other, 'other-google-subject', 'other@example.test'))
            c.execute('''INSERT INTO erp_connections(user_id,issuer,cognito_sub,email,refresh_encrypted,scope)
                SELECT %s,issuer,cognito_sub,email,refresh_encrypted,scope FROM erp_connections''', (other,))


@pytest.mark.parametrize('change', [
    {'nonce': 'wrong'}, {'email_verified': False}, {'aud': 'another-client'},
    {'identities': []}, {'identities': 'not-json'},
])
def test_invalid_identity_never_creates_user_or_session(environment, erp, change):
    config, google, db = environment
    federated(erp, google)
    erp.id_claims.update(change)
    with client_for(replace(config, login_provider='cognito_google'), google) as client:
        response = enter(client, erp)
        assert 'error=provider_error' in response.headers['location']
        assert not client.cookies.get(SESSION_COOKIE)
    with db.connect() as c:
        assert c.execute('SELECT count(*) n FROM users').fetchone()['n'] == 0


def test_callback_is_bound_to_browser_and_single_use(environment, erp):
    config, google, db = environment
    config = replace(config, login_provider='cognito_google')
    federated(erp, google)
    with client_for(config, google) as owner, client_for(config, google) as attacker:
        start = owner.post('/api/auth/google/start', json={'returnTo': config.return_url})
        state, code = erp.authorize(start.json()['authUrl'])
        params = {'state': state, 'code': code}
        assert 'invalid_state' in attacker.get('/api/auth/cognito/callback', params=params).headers['location']
        assert owner.get('/api/auth/cognito/callback', params=params).headers['location'] == config.return_url
        assert 'invalid_state' in owner.get('/api/auth/cognito/callback', params=params).headers['location']


@pytest.mark.parametrize('identities', [None, {}, 'null', [
    {'providerName': 'Google', 'providerType': 'Google', 'userId': 'one'},
    {'providerName': 'Google', 'providerType': 'Google', 'userId': 'two'},
]])
def test_ambiguous_provider_binding_is_rejected(identities):
    with pytest.raises(ErpError):
        google_subject({'identities': identities})
