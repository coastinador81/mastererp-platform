"""Amazon Vendor (149): mismo gateway que Seller, llave propia y solo la lista piloto. Datos ficticios."""
from dataclasses import replace
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4
import json
import logging

import psycopg
import pytest
from cryptography.fernet import Fernet
from test_amazon_oauth import (APP, BASE, PUBLIC, REFRESH, SELLER, callback, clients, disconnected, ready,
                               start)
from app.amazon_gateway import CALLBACK_PATH
from app.amazon_provider import AmazonConfig, AmazonProvider, partner_id_valid
from app.settings import load_settings

VBASE = '/api/connections/amazon-vendor'
GROUP = 'amzn1.vg.TEST-1234-ABCD'


def pilot_environment(environment):
    # Los ids de usuario nacen al entrar: la lista piloto se rellena después del login.
    config, google, db = environment
    pilot = []
    return (replace(config, amazon_vendor_pilot_user_ids=pilot), google, db), pilot


def ready_pilot(local, google, db, pilot):
    ready(local, google, db)
    with db.connect() as c:
        user = c.execute('SELECT id FROM users WHERE google_subject=%s', (google.subject,)).fetchone()
    pilot.append(str(user['id']))
    return user['id']


def vendor_start(local, gateway):
    response = local.post(VBASE + '/start')
    assert response.status_code == 200, response.text
    started = response.json()
    first = gateway.get(started['authUrl'])
    assert first.status_code == 303, first.text
    assert first.headers['location'].startswith(str(local.base_url).rstrip('/') + VBASE + '/bootstrap?')
    bound = local.get(first.headers['location'])
    assert bound.status_code == 303, bound.text
    resumed = gateway.get(bound.headers['location'])
    assert resumed.status_code == 303, resumed.text
    target = urlsplit(resumed.headers['location'])
    assert (target.scheme, target.netloc, target.path) == ('https', 'vendorcentral.amazon.es', '/apps/authorize/consent')
    params = parse_qs(target.query)
    assert params['application_id'] == [APP] and params['version'] == ['beta']
    assert params['redirect_uri'] == [PUBLIC + CALLBACK_PATH]
    return started, params['state'][0]


def flow(local, base, started):
    return local.get(base + '/flows/' + started['flowId'])


def test_vendor_happy_path_saves_its_own_encrypted_key_and_leaves_seller_untouched(environment):
    env, pilot = pilot_environment(environment)
    config, google, db = env
    with clients(env) as (local, gateway, amazon):
        assert local.get(VBASE).status_code == 401
        ready_pilot(local, google, db, pilot)
        status = local.get(VBASE).json()
        assert status['available'] is True and status['connection'] == {'status': 'disconnected'}
        started, state = vendor_start(local, gateway)
        assert flow(local, VBASE, started).json() == {'status': 'pending'}
        assert flow(local, BASE, started).status_code == 404
        response = callback(gateway, state, seller=GROUP)
        assert response.status_code == 200
        assert all(value not in response.text for value in [REFRESH, state, GROUP, 'fixture-auth-code', 'fixture-secret'])
        assert flow(local, VBASE, started).json() == {'status': 'success'}
        connection = local.get(VBASE).json()['connection']
        assert connection['status'] == 'connected' and set(connection) == {'status', 'connectedAt'}
        disconnected(local)
        with db.connect() as c:
            saved = c.execute('SELECT vendor_group_id,refresh_encrypted FROM amazon_vendor_connections').fetchone()
            assert saved['vendor_group_id'] == GROUP and saved['refresh_encrypted'] != REFRESH
            assert Fernet(config.encryption_key).decrypt(saved['refresh_encrypted'].encode()).decode() == REFRESH
            assert c.execute('SELECT count(*) AS n FROM amazon_connections').fetchone()['n'] == 0
            assert c.execute('SELECT partner FROM amazon_oauth_attempts').fetchone()['partner'] == 'vendor'
        assert callback(gateway, state, seller=GROUP).status_code == 400
        assert amazon.calls == ['fixture-auth-code']
        assert local.delete(VBASE, headers={'Origin': 'null'}).status_code == 403
        assert local.delete(VBASE).json()['amazonRevocationRequired'] is True
        assert local.get(VBASE).json()['connection'] == {'status': 'disconnected'}


def test_vendor_is_closed_without_the_pilot_list_and_has_no_amazon_initiated_entry(environment):
    _, google, db = environment
    with clients(environment) as (local, gateway, amazon):
        ready(local, google, db)
        assert local.get(VBASE).json()['available'] is False
        assert local.post(VBASE + '/start').status_code == 503
        with db.connect() as c:
            assert c.execute('SELECT count(*) AS n FROM amazon_oauth_attempts').fetchone()['n'] == 0
        assert local.get(VBASE + '/catalog/B0DSG4R95N').status_code == 503
        assert local.get(VBASE + '/intents/' + 'a' * 43).status_code == 404
        assert local.post(VBASE + '/intents/' + 'a' * 43 + '/accept').status_code == 404
        # Seller no cambia: su inicio sigue abierto con la misma app.
        assert local.post(BASE + '/start').status_code == 200
        assert amazon.calls == []


def test_vendor_start_needs_session_subscription_origin_and_configuration(environment):
    env, pilot = pilot_environment(environment)
    _, google, db = env
    with clients(env) as (local, gateway, amazon):
        assert local.post(VBASE + '/start').status_code == 401
        ready_pilot(local, google, db, pilot)
        assert local.post(VBASE + '/start', headers={'Origin': 'https://evil.example'}).status_code == 403
        assert local.post(VBASE + '/start', json={'vendorGroupId': GROUP}).status_code == 400
        with db.connect() as c:
            c.execute('UPDATE access_periods SET ends_at=now()')
        assert local.post(VBASE + '/start').status_code == 403


def test_leaving_the_pilot_list_stops_a_flow_already_started(environment):
    env, pilot = pilot_environment(environment)
    _, google, db = env
    with clients(env) as (local, gateway, amazon):
        ready_pilot(local, google, db, pilot)
        started = local.post(VBASE + '/start').json()
        first = gateway.get(started['authUrl'])
        assert first.status_code == 303, first.text
        pilot.clear()
        assert local.get(first.headers['location']).status_code == 503
        assert flow(local, VBASE, started).json() == {'status': 'pending'}
        assert amazon.calls == []


def test_vendor_group_is_unique_and_cannot_change_without_disconnecting(environment):
    env, pilot = pilot_environment(environment)
    _, google, db = env
    with clients(env) as (local, gateway, amazon):
        ready_pilot(local, google, db, pilot)
        _, state = vendor_start(local, gateway)
        assert callback(gateway, state, seller=GROUP).status_code == 200
        started, state = vendor_start(local, gateway)
        assert callback(gateway, state, seller='amzn1.vg.OTHER-GROUP').status_code == 400
        assert flow(local, VBASE, started).json() == {'status': 'error', 'error': 'vendor_changed'}
        google.subject = 'another-account'; google.email = 'another@example.test'
        ready_pilot(local, google, db, pilot)
        started, state = vendor_start(local, gateway)
        assert callback(gateway, state, seller=GROUP).status_code == 400
        assert flow(local, VBASE, started).json() == {'status': 'error', 'error': 'vendor_conflict'}
        with db.connect() as c:
            assert c.execute('SELECT count(*) AS n FROM amazon_vendor_connections').fetchone()['n'] == 1


@pytest.mark.parametrize('bad', ['', 'amzn1/vg', '-empieza-con-guion', 'grupo con espacios', 'x' * 129, 'grupo%2e'])
def test_vendor_callback_rejects_identifiers_outside_the_safe_set(environment, bad):
    env, pilot = pilot_environment(environment)
    _, google, db = env
    with clients(env) as (local, gateway, amazon):
        ready_pilot(local, google, db, pilot)
        started, state = vendor_start(local, gateway)
        assert callback(gateway, state, seller=bad).status_code == 400
        assert flow(local, VBASE, started).json() == {'status': 'error', 'error': 'invalid_response'}
        assert amazon.calls == []
        with db.connect() as c:
            assert c.execute('SELECT count(*) AS n FROM amazon_vendor_connections').fetchone()['n'] == 0


def test_seller_keeps_its_identifier_format_and_partner(environment):
    _, google, db = environment
    with clients(environment) as (local, gateway, amazon):
        ready(local, google, db)
        started, state, _ = start(local, gateway)
        with db.connect() as c:
            assert c.execute('SELECT partner FROM amazon_oauth_attempts').fetchone()['partner'] == 'seller'
        with pytest.raises(psycopg.errors.CheckViolation), db.connect() as c:
            c.execute("UPDATE amazon_oauth_attempts SET partner='otro'")
        assert flow(local, VBASE, started).status_code == 404
        assert callback(gateway, state, seller='SELLER-CON-GUION').status_code == 400
        assert flow(local, BASE, started).json() == {'status': 'error', 'error': 'invalid_response'}
        assert amazon.calls == []
        disconnected(local)


def test_disconnecting_one_partner_keeps_the_other(environment):
    env, pilot = pilot_environment(environment)
    _, google, db = env
    with clients(env) as (local, gateway, amazon):
        ready_pilot(local, google, db, pilot)
        _, state, _ = start(local, gateway)
        assert callback(gateway, state).status_code == 200
        _, state = vendor_start(local, gateway)
        assert callback(gateway, state, seller=GROUP).status_code == 200
        assert local.delete(VBASE).status_code == 200
        assert local.get(BASE).json()['connection']['sellerId'] == SELLER
        assert local.get(VBASE).json()['connection'] == {'status': 'disconnected'}
        _, state = vendor_start(local, gateway)
        assert callback(gateway, state, seller=GROUP).status_code == 200
        assert local.delete(BASE).status_code == 200
        disconnected(local)
        assert local.get(VBASE).json()['connection']['status'] == 'connected'


def test_starting_one_partner_replaces_the_other_pending_flow(environment):
    env, pilot = pilot_environment(environment)
    _, google, db = env
    with clients(env) as (local, gateway, amazon):
        ready_pilot(local, google, db, pilot)
        seller, seller_state, _ = start(local, gateway)
        vendor, vendor_state = vendor_start(local, gateway)
        assert flow(local, BASE, seller).json() == {'status': 'error', 'error': 'replaced'}
        assert callback(gateway, seller_state).status_code == 400
        assert flow(local, BASE, seller).json() == {'status': 'error', 'error': 'replaced'}
        assert callback(gateway, vendor_state, seller=GROUP).status_code == 200
        assert flow(local, VBASE, vendor).json() == {'status': 'success'}
        assert amazon.calls == ['fixture-auth-code']


def test_replaced_only_when_another_start_takes_over_and_cancelled_otherwise(environment):
    # 'replaced' vale para Seller y Vendor por igual; cancelar el flujo o desconectar sigue siendo 'cancelled'.
    env, pilot = pilot_environment(environment)
    _, google, db = env
    with clients(env) as (local, gateway, amazon):
        ready_pilot(local, google, db, pilot)
        vendor, _ = vendor_start(local, gateway)
        first, _, _ = start(local, gateway)
        assert flow(local, VBASE, vendor).json() == {'status': 'error', 'error': 'replaced'}
        second, _, _ = start(local, gateway)
        assert flow(local, BASE, first).json() == {'status': 'error', 'error': 'replaced'}
        assert local.delete(BASE + '/flows/' + second['flowId']).json() == {'cancelled': True}
        assert flow(local, BASE, second).json() == {'status': 'error', 'error': 'cancelled'}
        again, _ = vendor_start(local, gateway)
        assert local.delete(VBASE).status_code == 200
        assert flow(local, VBASE, again).json() == {'status': 'error', 'error': 'cancelled'}
        assert amazon.calls == []


def test_consent_origin_by_partner_and_identifier_patterns():
    provider = AmazonProvider(None, AmazonConfig(PUBLIC, APP, 'fixture-client', 'fixture-secret'))
    assert provider.authorization_url('st').startswith('https://sellercentral-europe.amazon.com/apps/authorize/consent?')
    assert provider.authorization_url('st', 'vendor').startswith('https://vendorcentral.amazon.es/apps/authorize/consent?')
    with pytest.raises(KeyError):
        provider.authorization_url('st', 'otro')
    assert partner_id_valid('seller', SELLER) and not partner_id_valid('seller', 'SELLER-1')
    assert partner_id_valid('vendor', GROUP) and partner_id_valid('vendor', 'A1B2C3')
    assert not partner_id_valid('vendor', 'a/b') and not partner_id_valid('vendor', None)


def test_the_same_amazon_id_cannot_be_both_seller_and_vendor(environment):
    # El retorno no dice de qué portal llegó el permiso: un id ya guardado como el otro tipo se rechaza
    # antes del canje, así que no se pide ninguna llave a Amazon.
    env, pilot = pilot_environment(environment)
    _, google, db = env
    with clients(env) as (local, gateway, amazon):
        ready_pilot(local, google, db, pilot)
        _, state, _ = start(local, gateway)
        assert callback(gateway, state).status_code == 200
        started, state = vendor_start(local, gateway)
        assert callback(gateway, state, seller=SELLER).status_code == 400
        assert flow(local, VBASE, started).json() == {'status': 'error', 'error': 'invalid_response'}
        assert amazon.calls == ['fixture-auth-code']
        assert local.delete(BASE).json()['amazonRevocationRequired'] is True
        _, state = vendor_start(local, gateway)
        assert callback(gateway, state, seller='GRUPOVENDOR1').status_code == 200
        started, state, _ = start(local, gateway)
        assert callback(gateway, state, seller='GRUPOVENDOR1').status_code == 400
        assert flow(local, BASE, started).json() == {'status': 'error', 'error': 'invalid_response'}
        assert amazon.calls == ['fixture-auth-code', 'fixture-auth-code']
        with db.connect() as c:
            assert c.execute('SELECT count(*) AS n FROM amazon_connections').fetchone()['n'] == 0
            assert c.execute('SELECT vendor_group_id FROM amazon_vendor_connections').fetchone()['vendor_group_id'] == 'GRUPOVENDOR1'


@pytest.mark.parametrize('content', ['{"userIds": ["no-es-un-uuid"]}', '{"userIds": [], "nota": "piloto"}',
                                     'no es json', '[]', '{"userIds": []}' + ' ' * 4096])
def test_a_bad_vendor_pilot_list_closes_vendor_for_everyone_without_stopping_the_api(
        tmp_path, monkeypatch, caplog, content):
    pilot = str(uuid4())
    (tmp_path / 'google-oauth.json').write_text(json.dumps({'web': {}}))
    (tmp_path / 'postgres-password').write_text('test-only')
    (tmp_path / 'encryption-key').write_text('test-only')
    monkeypatch.setenv('UONIFY_SECRETS_DIR', str(tmp_path))
    assert load_settings().amazon_vendor_pilot_user_ids == ()
    vendor = tmp_path / 'amazon-vendor-pilot-users.json'
    vendor.write_text(json.dumps({'userIds': [pilot]}))
    assert load_settings().amazon_vendor_pilot_user_ids == (pilot,)
    vendor.write_text(content)
    with caplog.at_level(logging.WARNING, logger='app.settings'):
        assert load_settings().amazon_vendor_pilot_user_ids == ()
    assert 'amazon-vendor-pilot-users.json no es válida' in caplog.text
    assert 'no-es-un-uuid' not in caplog.text and 'nota' not in caplog.text
    # Las demás listas piloto siguen igual de estrictas: una mal escrita impide arrancar.
    (tmp_path / 'adk-pilot-users.json').write_text(content)
    with pytest.raises(RuntimeError, match='piloto adk-pilot-users.json'):
        load_settings()
