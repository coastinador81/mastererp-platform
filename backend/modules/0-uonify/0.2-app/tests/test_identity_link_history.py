"""Retired linking routes do not remove audit data or deletion safeguards."""
from uuid import uuid4
import pytest
from conftest import client_for, login
from app.account_deletion_data import blockers


@pytest.mark.parametrize('status', ['applying', 'uncertain', 'linked'])
def test_historical_link_keeps_its_deletion_guard_without_exposing_the_old_routes(environment, status):
    config, google, db = environment
    with client_for(config, google) as client:
        login(client, google)
        with db.connect() as connection:
            owner = connection.execute('SELECT id FROM users').fetchone()['id']
            attempt = uuid4()
            connection.execute('''INSERT INTO erp_identity_link_attempts
                (id,user_id,session_hash,browser_hash,google_subject,google_email,
                 cognito_issuer,cognito_sub,cognito_username,service,status,
                 google_verified_at,native_verified_at,expires_at)
                VALUES(%s,%s,'history-session','history-browser',%s,%s,
                 'https://issuer.example.test/pool','historical-native','native-test',
                 'erp',%s,now(),now(),now()+interval '10 minutes')''',
                (attempt,owner,google.subject,google.email,status))
            blocked = any(item['code'] == 'identity_link' for item in blockers(connection,owner))
            assert blocked == (status in ('applying','uncertain'))
        assert client.get('/api/connections/erp/identity-link').status_code == 404
        assert client.post('/api/connections/erp/identity-link/start',json={}).status_code == 404
        assert client.get('/api/auth/mastererp/link-native').status_code == 404
        with db.connect() as connection:
            assert connection.execute('SELECT status FROM erp_identity_link_attempts WHERE id=%s',
                                      (attempt,)).fetchone()['status'] == status
