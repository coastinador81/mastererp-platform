"""Regression cases for read-only retry and the Ecommerce OAuth destination."""
from urllib.parse import parse_qs, urlparse
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4
import httpx
import pytest
from conftest import client_for
from test_mastererp_connection import erp, ready, connect, row, user_id, BASE, CALLBACK
from app import mastererp_store as store
from app.mastererp_types import ErpError
from app.mastererp_config import load_mastererp_config


def test_directory_retries_one_401_with_fresh_access_token(environment, erp, monkeypatch):
    config, google, db = environment
    with client_for(config, google) as client:
        ready(client, google, db)
        connect(client, erp)
        client.get(BASE)
        calls = []
        original = erp.spaces_response

        def once(request):
            calls.append(request.headers['authorization'])
            if len(calls) == 1:
                return httpx.Response(401, json={'error': 'invalid_identity'})
            return original(request)

        monkeypatch.setattr(erp, 'spaces_response', once)
        status = client.get(BASE).json()
        assert status['connection']['status'] == 'connected'
        assert len(calls) == 2 and calls[0] != calls[1]


def test_ecommerce_recovery_returns_to_ecommerce(environment, erp):
    config, google, db = environment
    with client_for(config, google) as client:
        ready(client, google, db)
        start = client.post(BASE + '/start', json={'popup': False, 'service': 'ecommerce'})
        state, code = erp.authorize(start.json()['authUrl'])
        done = client.get(CALLBACK, params={'state': state, 'code': code})
        query = parse_qs(urlparse(done.headers['location']).query)
        assert done.status_code == 303 and query['service'] == ['ecommerce']
        assert query['erp'] == ['return']


def test_two_sessions_share_one_rotating_refresh_without_spurious_change(environment, erp):
    config, google, db = environment
    with client_for(config, google) as client:
        ready(client, google, db)
        connect(client, erp)
    erp.rotate = True
    store._tokens.clear()
    provider = store.credential_provider(db, config, user_id(db))
    start = Barrier(2)

    def obtain():
        start.wait(timeout=10)
        return provider()

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(obtain), pool.submit(obtain)]
        credentials = [future.result(timeout=20) for future in futures]
    assert erp.refreshes == 1
    assert credentials[0].access_token == credentials[1].access_token
    assert credentials[0].fingerprint == credentials[1].fingerprint


def test_unique_constraint_race_is_a_typed_conflict_and_rolls_back(environment, erp):
    config, google, db = environment
    with client_for(config, google) as client:
        ready(client, google, db)
        connect(client, erp)
    original = row(db)
    other = uuid4()
    with db.connect() as c:
        c.execute('INSERT INTO users(id,google_subject,email) VALUES(%s,%s,%s)',
                  (other, 'other-google-subject', 'other@example.test'))

    class Missing:
        def fetchone(self):
            return None

    class StalePrecheck:
        # Force the database-constraint path as if another writer won the race
        # after the optimistic check. The real PostgreSQL index rejects the insert.
        def __init__(self, connection):
            self.connection = connection

        def execute(self, query, params):
            if 'SELECT user_id FROM erp_connections' in query:
                return Missing()
            return self.connection.execute(query, params)

    with pytest.raises(ErpError) as rejected:
        with db.connect() as c:
            store.save(StalePrecheck(c), other, load_mastererp_config().issuer,
                       {'sub': original['cognito_sub'], 'email': 'other@example.test'},
                       original['refresh_encrypted'], original['scope'], 'connected', None, None)
    assert rejected.value.code == 'erp_changed'
    assert row(db)['refresh_encrypted'] == original['refresh_encrypted']

def test_manual_erp_connection_does_not_require_google_billing_or_uony_activation(environment, erp):
    from conftest import login
    config, google, db = environment
    with client_for(config, google) as client:
        assert client.get(BASE).status_code == 401
        login(client, google)
        assert client.get('/api/billing/workspace-access').json()['status'] == 'onboarding_required'
        connect(client, erp)
        result = client.get(BASE)
        assert result.status_code == 200
        assert result.json()['accessAllowed'] is True
        assert result.json()['connection']['status'] == 'connected'
        # Reading module access must never complete Uony onboarding or grant a period.
        assert client.get('/api/billing/workspace-access').json()['status'] == 'onboarding_required'
