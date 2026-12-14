"""One Cognito identity through Google or email, without matching accounts by email."""
from dataclasses import replace
from urllib.parse import parse_qs,urlparse
from conftest import client_for,login
from test_mastererp_connection import erp,ready,connect,user_id,row
from test_cognito_login import federated,enter


def email_login(client,erp):
    response=client.get('/api/auth/email/entrar')
    assert response.status_code==303
    query=parse_qs(urlparse(response.headers['location']).query)
    assert query['identity_provider']==['COGNITO']
    assert query['redirect_uri'][0].endswith('/api/auth/cognito/callback')
    state,code=erp.authorize(response.headers['location'])
    return client.get('/api/auth/cognito/callback',params={'state':state,'code':code})


def test_email_preserves_existing_user_and_survives_logout_without_a_google_claim(environment,erp):
    config,google,db=environment
    with client_for(config,google) as legacy:
        ready(legacy,google,db)
        connect(legacy,erp)
        owner=user_id(db)
    with client_for(replace(config,login_provider='cognito_google'),google) as client:
        assert email_login(client,erp).headers['location']==config.return_url
        assert client.get('/api/auth/session').json()['identity']['provider']=='email'
        assert user_id(db)==owner
        response=client.post('/api/auth/logout',json={'scope':'all'})
        assert response.json()['logoutUrl']=='/api/auth/cognito/logout'
        assert row(db) is None
        closing=client.get('/api/auth/cognito/logout')
        assert urlparse(closing.headers['location']).path=='/logout'
        assert parse_qs(urlparse(closing.headers['location']).query)['logout_uri']==[config.origin+'/']
        assert email_login(client,erp).headers['location']==config.return_url
        with db.connect() as connection:
            assert connection.execute('SELECT count(*) n FROM users').fetchone()['n']==1
            assert connection.execute('SELECT user_id FROM auth_identities').fetchone()['user_id']==owner


def test_new_email_user_has_no_fake_google_subject_and_does_not_gain_a_tenant(environment,erp):
    config,google,db=environment
    erp.spaces=[]
    with client_for(replace(config,login_provider='cognito_google'),google) as client:
        assert email_login(client,erp).headers['location']==config.return_url
        assert client.get('/api/auth/session').json()['authenticated']
        with db.connect() as connection:
            user=connection.execute('SELECT * FROM users').fetchone()
            assert user['google_subject'] is None
            assert connection.execute('SELECT count(*) n FROM auth_identities').fetchone()['n']==1
        assert row(db)['tenant_id'] is None and row(db)['company_id'] is None


def test_same_email_does_not_merge_an_unrelated_google_user(environment,erp):
    config,google,db=environment
    with client_for(config,google) as legacy:
        login(legacy,google)
        owner=user_id(db)
    erp.email=google.email
    with client_for(replace(config,login_provider='cognito_google'),google) as client:
        assert email_login(client,erp).headers['location']==config.return_url
        with db.connect() as connection:
            assert connection.execute('SELECT count(*) n FROM users').fetchone()['n']==2
            assert connection.execute('SELECT user_id FROM auth_identities').fetchone()['user_id']!=owner


def test_google_and_email_return_to_the_same_cognito_account(environment,erp):
    config,google,db=environment
    with client_for(replace(config,login_provider='cognito_google'),google) as client:
        email_login(client,erp)
        owner=user_id(db)
        client.post('/api/auth/logout')
        federated(erp,google)
        assert enter(client,erp).headers['location']==config.return_url
        assert user_id(db)==owner
        with db.connect() as connection:
            assert connection.execute('SELECT count(*) n FROM users').fetchone()['n']==1
            assert connection.execute('SELECT count(*) n FROM auth_identities').fetchone()['n']==1


def test_logout_bridge_without_server_proof_never_redirects_to_cognito(environment,erp):
    config,google,_=environment
    with client_for(replace(config,login_provider='cognito_google'),google) as client:
        assert client.get('/api/auth/cognito/logout').headers['location']==config.origin+'/'


def test_central_mode_disables_one_tap_and_publishes_only_google(environment,erp):
    config,google,_=environment
    with client_for(replace(config,login_provider='cognito_google'),google) as client:
        body=client.get('/api/auth/config').json()
        # Decisión del propietario (12-12): la ventana de acceso solo ofrece Google.
        assert body['providers']==['google']
        assert body['oneTap'] is False
        assert client.get('/api/auth/email/entrar',headers={'Sec-Fetch-Dest':'iframe'}).status_code==400


def test_first_google_service_consent_does_not_change_the_native_authentication_identity(environment,erp):
    from app.google_account import authorize_service_account
    config,google,db=environment
    with client_for(replace(config,login_provider='cognito_google'),google) as client:
        email_login(client,erp)
        with db.connect() as connection:
            user=connection.execute('SELECT * FROM users FOR UPDATE').fetchone()
            assert authorize_service_account(connection,user,google.subject)
            assert user['google_subject']==google.subject
            assert connection.execute('SELECT subject FROM auth_identities').fetchone()['subject']==erp.sub
            assert not authorize_service_account(connection,user,'another-google-subject')


def test_old_connection_controls_cannot_disconnect_the_central_login(environment,erp):
    config,google,_=environment
    with client_for(replace(config,login_provider='cognito_google'),google) as client:
        email_login(client,erp)
        assert client.post('/api/connections/erp/start',json={}).status_code==409
        assert client.delete('/api/connections/erp').status_code==409
        assert client.get('/api/connections/erp/identity-link').status_code==404
        assert client.get('/api/auth/session').json()['authenticated']
