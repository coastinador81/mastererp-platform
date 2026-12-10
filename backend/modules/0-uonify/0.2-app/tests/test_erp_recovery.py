"""Regression cases for read-only retry and the Ecommerce OAuth destination."""
from urllib.parse import parse_qs, urlparse
import httpx
from conftest import client_for
from test_mastererp_connection import erp, ready, connect, BASE, CALLBACK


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
