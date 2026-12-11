"""Alta de productos Vendor: validar con VALIDATION_PREVIEW y publicar solo con el interruptor. Datos ficticios."""
from dataclasses import replace
import httpx
import pytest
from test_amazon_oauth import APP, PUBLIC, REFRESH, clients
from test_amazon_vendor_oauth import VBASE, pilot_environment, ready_pilot
from test_amazon_vendor_read import connect_vendor
from app.amazon_catalog import AmazonReadError
from app.amazon_listings_provider import AmazonSubmissionUnknown
from app.amazon_provider import AmazonConfig
from app.amazon_vendor_listing import AmazonVendorListings, PUBLISH_FLAG

LBASE = VBASE + '/listings'
BODY = {'market': 'ES', 'vendorCode': 'AB1CD', 'sku': 'UON-TEST-01', 'productType': 'WATCH',
        'attributes': {'item_name': [{'value': 'Reloj de prueba', 'language_tag': 'es_ES'}]}}
ISSUE = {'code': '90220', 'message': 'Falta «brand».', 'severity': 'ERROR', 'attributeNames': ['brand'],
         'categories': ['MISSING_ATTRIBUTE']}


class FakeListings:
    calls = []
    result = None
    failure = None

    def __init__(self, config):
        assert config.ready

    def authenticate(self, refresh):
        FakeListings.calls.append(('authenticate', refresh))

    def put(self, market, vendor_code, sku, product_type, attributes, preview):
        FakeListings.calls.append(('put', market, vendor_code, sku, product_type, preview))
        if FakeListings.failure:
            raise FakeListings.failure
        return FakeListings.result or {'status': 'VALID' if preview else 'ACCEPTED', 'submissionId': 's-1',
                                       'issues': [], 'requestId': 'r-1'}


@pytest.fixture
def fake(monkeypatch):
    FakeListings.calls, FakeListings.result, FakeListings.failure = [], None, None
    monkeypatch.setattr('app.amazon_vendor_listing.AmazonVendorListings', FakeListings)
    return FakeListings


def test_validation_preview_reaches_amazon_and_publish_stays_closed(environment, fake):
    env, pilot = pilot_environment(environment)
    config, google, db = env
    with clients(env) as (local, gateway, amazon):
        assert local.post(LBASE + '/validate', json=BODY).status_code == 401
        user = ready_pilot(local, google, db, pilot)
        missing = local.post(LBASE + '/validate', json=BODY)
        assert missing.status_code == 409 and missing.json()['error'] == 'amazon_vendor_not_connected'
        connect_vendor(config, db, user)
        fake.result = {'status': 'INVALID', 'submissionId': 's-2', 'issues': [ISSUE], 'requestId': 'r-2'}
        response = local.post(LBASE + '/validate', json=BODY)
        assert response.status_code == 200, response.text
        assert response.json()['mode'] == 'validation' and response.json()['status'] == 'INVALID'
        assert fake.calls == [('authenticate', REFRESH), ('put', 'ES', 'AB1CD', 'UON-TEST-01', 'WATCH', True)]
        closed = local.post(LBASE + '/publish', json=BODY)
        assert closed.status_code == 403 and closed.json()['error'] == 'publish_disabled'
        assert len(fake.calls) == 2
        assert local.get(LBASE + '/publish-status').json() == {'publishEnabled': False}


def test_publish_needs_the_owner_flag(environment, fake, tmp_path):
    (tmp_path / PUBLISH_FLAG).write_text('')
    env, pilot = pilot_environment(environment)
    config, google, db = env
    env = (replace(config, secrets_directory=str(tmp_path)), google, db)
    with clients(env) as (local, gateway, amazon):
        connect_vendor(config, db, ready_pilot(local, google, db, pilot))
        response = local.post(LBASE + '/publish', json=BODY)
        assert response.status_code == 200 and response.json()['status'] == 'ACCEPTED'
        assert fake.calls[-1][-1] is False
        fake.failure = AmazonSubmissionUnknown('submission_outcome_unknown')
        unknown = local.post(LBASE + '/publish', json=BODY)
        assert unknown.status_code == 502 and unknown.json()['error'] == 'submission_outcome_unknown'


@pytest.mark.parametrize('change', [{'market': 'UK'}, {'vendorCode': 'ab1cd'}, {'vendorCode': 'AB1CDE'},
                                    {'sku': 'a/b'}, {'productType': 'watch'}, {'attributes': {}},
                                    {'attributes': {'Item': [1]}}, {'attributes': {'item_name': []}}])
def test_malformed_listings_never_reach_amazon(environment, fake, change):
    env, pilot = pilot_environment(environment)
    config, google, db = env
    with clients(env) as (local, gateway, amazon):
        connect_vendor(config, db, ready_pilot(local, google, db, pilot))
        assert local.post(LBASE + '/validate', json={**BODY, **change}).status_code == 400
        assert fake.calls == []


@pytest.mark.parametrize('status,expected,code', [(403, 403, 'vendor_code_denied'), (503, 503, 'amazon_unavailable')])
def test_amazon_errors_are_explained_without_details(environment, fake, status, expected, code):
    env, pilot = pilot_environment(environment)
    config, google, db = env
    fake.failure = AmazonReadError('submission_http_error', status)
    with clients(env) as (local, gateway, amazon):
        connect_vendor(config, db, ready_pilot(local, google, db, pilot))
        response = local.post(LBASE + '/validate', json=BODY)
        assert response.status_code == expected and response.json()['error'] == code
        assert REFRESH not in response.text


def provider(handler):
    listings = AmazonVendorListings(AmazonConfig(PUBLIC, APP, 'fixture-client', 'fixture-secret'),
                                    transport=httpx.MockTransport(handler), sleep=lambda _: None)
    listings.authenticate(REFRESH)
    return listings


def token_or(response):
    def handler(request):
        if request.url.host == 'api.amazon.com':
            return httpx.Response(200, json={'access_token': 'fixture-access-token-0123456789'})
        handler.seen.append(request)
        return response(request) if callable(response) else response
    handler.seen = []
    return handler


def test_preview_is_one_put_with_validation_mode_and_product_only():
    handler = token_or(httpx.Response(200, json={'sku': 'UON-TEST-01', 'status': 'INVALID', 'submissionId': 's',
                                                 'issues': [ISSUE, 'x']}, headers={'x-amzn-requestid': 'req'}))
    result = provider(handler).put('DE', 'AB1CD', 'UON-TEST-01', 'WATCH', BODY['attributes'], True)
    [put] = handler.seen
    assert put.method == 'PUT' and put.url.path == '/listings/2021-08-01/items/AB1CD/UON-TEST-01'
    assert dict(put.url.params) == {'marketplaceIds': 'A1PA6795UKMFR9', 'issueLocale': 'de_DE',
                                    'includedData': 'issues', 'mode': 'VALIDATION_PREVIEW'}
    assert put.read() == httpx.Request('PUT', 'https://x', json={
        'productType': 'WATCH', 'requirements': 'LISTING_PRODUCT_ONLY', 'attributes': BODY['attributes']}).read()
    assert result == {'status': 'INVALID', 'submissionId': 's', 'requestId': 'req', 'issues': [
        {'code': '90220', 'message': 'Falta «brand».', 'severity': 'ERROR', 'attributeNames': ['brand']}]}


def test_publish_has_no_mode_and_is_never_retried():
    handler = token_or(httpx.Response(503))
    with pytest.raises(AmazonSubmissionUnknown):
        provider(handler).put('ES', 'AB1CD', 'UON-TEST-01', 'WATCH', BODY['attributes'], False)
    assert len(handler.seen) == 1 and 'mode' not in handler.seen[0].url.params


def test_amazon_400_errors_come_back_as_issues():
    handler = token_or(httpx.Response(400, json={'errors': [{'code': 'InvalidInput', 'message': 'Bad'}]}))
    with pytest.raises(AmazonReadError) as error:
        provider(handler).put('ES', 'AB1CD', 'UON-TEST-01', 'WATCH', BODY['attributes'], True)
    assert error.value.status == 400
    assert error.value.issues == [{'code': 'InvalidInput', 'message': 'Bad', 'severity': '', 'attributeNames': []}]
