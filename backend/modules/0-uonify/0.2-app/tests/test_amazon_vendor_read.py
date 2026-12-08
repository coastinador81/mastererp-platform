"""Lectura Vendor (149): un ASIN con summaries y vendorDetails, solo GET y solo la lista piloto. Datos ficticios."""
from types import SimpleNamespace
import httpx
import pytest
from cryptography.fernet import Fernet
from test_amazon_oauth import APP, BASE, PUBLIC, REFRESH, clients
from test_amazon_vendor_oauth import GROUP, VBASE, pilot_environment, ready_pilot
from app.amazon_catalog import AmazonCatalog, AmazonReadError
from app.amazon_provider import AmazonConfig

ASIN = 'B0DSG4R95N'


class FakeCatalog:
    calls = []
    failure = None

    def __init__(self, config):
        assert config.ready

    def authenticate(self, refresh):
        FakeCatalog.calls.append(('authenticate', refresh))
        if FakeCatalog.failure and FakeCatalog.failure[0] == 'lwa_refresh_http_error':
            raise AmazonReadError(*FakeCatalog.failure)

    def vendor_catalog_item(self, asin, market):
        FakeCatalog.calls.append(('item', asin, market))
        if FakeCatalog.failure:
            raise AmazonReadError(*FakeCatalog.failure)
        return {'asin': asin, 'otro': {'no': 'sale'},
                'summaries': [{'marketplaceId': 'A1RKKUPIHCS9HS', 'itemName': 'Bloques de prueba',
                               'browseClassification': {'displayName': 'Construcción', 'classificationId': '1'},
                               'contributors': [{'value': 'no sale'}]}, 'x'],
                'vendorDetails': [{'marketplaceId': 'A1RKKUPIHCS9HS', 'brandCode': 'MARCA9', 'manufacturerCode': 'FABRICA1',
                                   'manufacturerCodeParent': 'FABRICA0', 'productGroup': 'Juguete',
                                   'productCategory': {'displayName': 'Bloques', 'value': '30500'}}]}


@pytest.fixture
def fake_catalog(monkeypatch):
    FakeCatalog.calls, FakeCatalog.failure = [], None
    monkeypatch.setattr('app.amazon_vendor_read.AmazonCatalog', FakeCatalog)
    return FakeCatalog


def connect_vendor(config, db, user_id):
    with db.connect() as c:
        c.execute('INSERT INTO amazon_vendor_connections(user_id,vendor_group_id,refresh_encrypted) VALUES(%s,%s,%s)',
                  (user_id, GROUP, Fernet(config.encryption_key).encrypt(REFRESH.encode()).decode()))


def test_vendor_catalog_returns_only_summaries_and_vendor_details(environment, fake_catalog):
    env, pilot = pilot_environment(environment)
    config, google, db = env
    with clients(env) as (local, gateway, amazon):
        assert local.get(VBASE + '/catalog/' + ASIN).status_code == 401
        user = ready_pilot(local, google, db, pilot)
        missing = local.get(VBASE + '/catalog/' + ASIN)
        assert missing.status_code == 409 and missing.json()['error'] =='amazon_vendor_not_connected'
        assert fake_catalog.calls == []
        connect_vendor(config, db, user)
        response = local.get(VBASE + '/catalog/' + ASIN, params={'market': 'DE'})
        assert response.status_code == 200, response.text
        assert response.json() == {
            'asin': ASIN, 'market': 'DE',
            'summaries': [{'itemName': 'Bloques de prueba',
                           'browseClassification': {'displayName': 'Construcción', 'classificationId': '1'}}],
            'vendorDetails': [{'productGroup': 'Juguete', 'productCategory': {'displayName': 'Bloques', 'value': '30500'}}]}
        assert all(value not in response.text for value in [REFRESH, GROUP, 'FABRICA', 'MARCA9', 'A1RKKUPIHCS9HS'])
        assert fake_catalog.calls == [('authenticate', REFRESH), ('item', ASIN, 'DE')]
        assert local.get(VBASE + '/catalog/' + ASIN).json()['market'] == 'ES'


@pytest.mark.parametrize('path,params', [(ASIN.lower(), {}), (ASIN, {'market': 'UK'}), (ASIN, {'market': 'es'}),
                                         ('B0DSG4R95', {})])
def test_vendor_catalog_rejects_malformed_requests_before_amazon(environment, fake_catalog, path, params):
    env, pilot = pilot_environment(environment)
    config, google, db = env
    with clients(env) as (local, gateway, amazon):
        connect_vendor(config, db, ready_pilot(local, google, db, pilot))
        assert local.get(VBASE + '/catalog/' + path, params=params).status_code == 400
        assert fake_catalog.calls == []


@pytest.mark.parametrize('failure,expected,code', [
    (('vendor_catalog_item_http_error', 404), 404, 'item_not_found'),
    (('vendor_catalog_item_http_error', 403), 503, 'amazon_unavailable'),
    (('vendor_catalog_item_network_error', None), 503, 'amazon_unavailable'),
    (('lwa_refresh_http_error', 400), 409, 'amazon_vendor_reconnect'),
    (('lwa_refresh_http_error', 500), 503, 'amazon_unavailable')])
def test_vendor_catalog_maps_amazon_failures_without_details(environment, fake_catalog, failure, expected, code):
    env, pilot = pilot_environment(environment)
    config, google, db = env
    fake_catalog.failure = failure
    with clients(env) as (local, gateway, amazon):
        connect_vendor(config, db, ready_pilot(local, google, db, pilot))
        response = local.get(VBASE + '/catalog/' + ASIN)
        assert response.status_code == expected and response.json()['error'] == code
        assert 'http_error' not in response.text and REFRESH not in response.text


def test_vendor_reads_have_their_own_per_account_limit(environment, fake_catalog, monkeypatch):
    env, pilot = pilot_environment(environment)
    config, google, db = env
    monkeypatch.setattr('app.amazon_vendor_read.READS_PER_MINUTE', 2)
    # Reloj fijo: el cubo es el minuto de reloj y, sin esto, un cambio de minuto entre las tres
    # lecturas abriría un cubo nuevo y la tercera daría 200.
    monkeypatch.setattr('app.amazon_vendor_read.time', SimpleNamespace(time=lambda: 1_800_000_030.0))
    with clients(env) as (local, gateway, amazon):
        connect_vendor(config, db, ready_pilot(local, google, db, pilot))
        assert [local.get(VBASE + '/catalog/' + ASIN).status_code for _ in range(3)] == [200, 200, 429]
        assert len([call for call in fake_catalog.calls if call[0] == 'item']) == 2
        # El cubo es propio: los inicios OAuth desde la misma IP no se ven afectados.
        assert local.post(BASE + '/start').status_code == 200


def test_vendor_catalog_item_is_a_single_get_with_vendor_details():
    seen = []

    def handler(request):
        seen.append(request)
        if request.url.host == 'api.amazon.com':
            return httpx.Response(200, json={'access_token': 'fixture-access-token-0123456789'})
        return httpx.Response(200, json={'asin': ASIN})

    catalog = AmazonCatalog(AmazonConfig(PUBLIC, APP, 'fixture-client', 'fixture-secret'),
                            transport=httpx.MockTransport(handler), sleep=lambda _: None)
    catalog.authenticate(REFRESH)
    assert catalog.vendor_catalog_item(ASIN, 'DE') == {'asin': ASIN}
    item = seen[-1]
    assert [request.method for request in seen] == ['POST', 'GET']
    assert item.url.host == 'sellingpartnerapi-eu.amazon.com'
    assert item.url.path == '/catalog/2022-04-01/items/' + ASIN
    assert dict(item.url.params) == {'marketplaceIds': 'A1PA6795UKMFR9', 'includedData': 'summaries,vendorDetails',
                                     'locale': 'de_DE'}
    for asin, market in [(ASIN.lower(), 'ES'), (ASIN, 'UK')]:
        with pytest.raises(AmazonReadError):
            catalog.vendor_catalog_item(asin, market)
    assert len(seen) == 2
