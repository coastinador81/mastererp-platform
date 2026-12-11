"""A+ con la conexión Vendor: leer abierto, escribir cerrado sin el fichero del dueño. Datos ficticios."""
from dataclasses import replace
import json
import httpx
import pytest
from test_amazon_oauth import APP, PUBLIC, REFRESH, clients
from test_amazon_vendor_oauth import pilot_environment, ready_pilot
from test_amazon_vendor_read import connect_vendor
from app.amazon_catalog import AmazonReadError
from app.amazon_provider import AmazonConfig
from app.amazon_vendor_aplus import AmazonVendorAplus, document
from app.amazon_vendor_listing import PUBLISH_FLAG

ABASE = '/api/amazon/aplus'
ES = 'A1RKKUPIHCS9HS'
OVERLAY = {'type': 'STANDARD_IMAGE_TEXT_OVERLAY', 'fields': {
    'uploadDestinationId': 'aplus-media/abc.jpg', 'altText': 'Imagen', 'headline': 'Reloj', 'subheadline': '', 'width_px': 970,
    'height_px': 300}}
SAVE = {'asin': 'B0TEST0001', 'marketplace_id': ES, 'country_code': 'ES', 'modules': [OVERLAY]}


class FakeAplus:
    calls = []

    def __init__(self, config, transport=None):
        assert config.ready

    def authenticate(self, refresh):
        FakeAplus.calls.append(('authenticate',))

    def search(self, marketplace, asin, page_token=None):
        FakeAplus.calls.append(('search', marketplace, asin))
        return {'contentMetadataRecords': [], 'nextPageToken': None}

    def published(self, marketplace, asin, locale):
        FakeAplus.calls.append(('published', marketplace, asin, locale))
        return {'filtered': []}

    def detail(self, marketplace, key):
        return {'contentRecord': {'contentReferenceKey': key}}

    def save(self, marketplace, key, payload):
        FakeAplus.calls.append(('save', key, payload['contentDocument']['locale']))
        return {'contentReferenceKey': key or 'crk-1'}

    def link(self, marketplace, key, asin):
        FakeAplus.calls.append(('link', key, asin))

    def submit(self, marketplace, key):
        FakeAplus.calls.append(('submit', key))
        error = AmazonReadError('aplus_submit_http_error', 400)
        error.issues = [{'code': 'X', 'message': 'Falta texto'}]
        raise error


@pytest.fixture
def fake(monkeypatch):
    FakeAplus.calls = []
    monkeypatch.setattr('app.amazon_vendor_aplus.AmazonVendorAplus', FakeAplus)
    return FakeAplus


def test_reads_open_and_writes_closed_without_owner_flag(environment, fake):
    env, pilot = pilot_environment(environment)
    config, google, db = env
    with clients(env) as (local, gateway, amazon):
        assert local.get(ABASE + '/search', params={'asin': 'B0TEST0001'}).status_code == 401
        user = ready_pilot(local, google, db, pilot)
        assert local.get(ABASE + '/search', params={'asin': 'B0TEST0001'}).status_code == 409
        connect_vendor(config, db, user)
        assert local.get(ABASE + '/search', params={'asin': 'B0TEST0001', 'marketplace_id': ES}).status_code == 200
        assert local.get(ABASE + '/list', params={'asin': 'B0TEST0001', 'marketplace_id': 'A1PA6795UKMFR9'}).status_code == 200
        assert fake.calls[-1] == ('published', 'A1PA6795UKMFR9', 'B0TEST0001', 'de_DE')
        assert local.get(ABASE + '/detail', params={'contentReferenceKey': 'crk-9'}).status_code == 200
        for path, params in [('/search', {'asin': 'b0'}), ('/list', {'asin': 'B0TEST0001', 'marketplace_id': 'XX'}),
                             ('/detail', {'contentReferenceKey': '../x'}), ('/image-proxy', {'uploadDestinationId': 'a/../b'})]:
            assert local.get(ABASE + path, params=params).status_code == 400
        before = len(fake.calls)
        for method, path, body in [('post', '/create', SAVE), ('put', '/update', {**SAVE, 'contentReferenceKey': 'k'}),
                                   ('post', '/create_link', SAVE), ('post', '/create_publish', SAVE),
                                   ('post', '/upload-destination', {'contentType': 'image/jpeg', 'contentMD5': 'a' * 32}),
                                   ('post', '/upload-to-s3', {'uploadUrl': 'https://b.s3.amazonaws.com/k', 'fileContent': 'eA==',
                                                              'contentType': 'image/jpeg'})]:
            response = getattr(local, method)(ABASE + path, json=body)
            assert response.status_code == 403 and response.json()['error'] == 'publish_disabled', path
        assert len(fake.calls) == before


def test_writes_with_owner_flag_keep_draft_when_a_step_fails(environment, fake, tmp_path):
    (tmp_path / PUBLISH_FLAG).write_text('')
    env, pilot = pilot_environment(environment)
    config, google, db = env
    env = (replace(config, secrets_directory=str(tmp_path)), google, db)
    with clients(env) as (local, gateway, amazon):
        connect_vendor(config, db, ready_pilot(local, google, db, pilot))
        result = local.post(ABASE + '/create_publish', json=SAVE).json()
        assert result['contentReferenceKey'] == 'crk-1' and result['status'] == 'linked'
        assert result['warnings'][0]['step'] == 'submit' and result['warnings'][0]['details'] == 'Falta texto'
        assert fake.calls[-3:] == [('save', None, 'es-ES'), ('link', 'crk-1', 'B0TEST0001'), ('submit', 'crk-1')]
        missing = {**SAVE, 'modules': [{**OVERLAY, 'fields': {**OVERLAY['fields'], 'uploadDestinationId': 'dummy-image-id'}}]}
        assert local.post(ABASE + '/create', json=missing).json()['error'] == 'aplus_image_missing'
        assert local.post(ABASE + '/upload-to-s3', json={'uploadUrl': 'https://evil.example.test/k', 'fileContent': 'eA==',
                                                         'contentType': 'image/jpeg'}).status_code == 400


def test_document_maps_modules_like_the_previous_service():
    four = {'type': 'STANDARD_FOUR_IMAGE_TEXT', 'fields': {'images': ['i1', 'i2'], 'texts': ['Uno', '']}}
    specs = {'type': 'STANDARD_SINGLE_IMAGE_SPECS_DETAIL', 'fields': {'uploadDestinationId': 'i3', 'headline': 'Datos',
                                                                    'specs': [{'label': 'Acero'}, {'label': ''}]}}
    doc = document('B0TEST0001', [OVERLAY, four, specs], 'fr_FR')['contentDocument']
    assert doc['name'] == 'B0TEST0001' and doc['locale'] == 'fr-FR' and doc['contentType'] == 'EMC'
    overlay, grid, detail = doc['contentModuleList']
    assert overlay['standardImageTextOverlay']['block'] == {'image': {
        'uploadDestinationId': 'aplus-media/abc.jpg', 'altText': 'Imagen', 'imageCropSpecification': {'size': {
            'width': {'value': 970, 'units': 'pixels'}, 'height': {'value': 300, 'units': 'pixels'}}}},
        'headline': {'value': 'Reloj'}}
    assert set(grid['standardFourImageText']) == {'block1', 'block2'} and 'headline' not in grid['standardFourImageText']['block2']
    assert detail['standardSingleImageSpecsDetail']['specificationListBlock']['block']['textList'] == [
        {'text': {'value': 'Acero'}, 'position': 1}]
    assert 'None' not in json.dumps(doc)


def client(routes):
    seen = []

    def handler(request):
        seen.append(request)
        if request.url.host == 'api.amazon.com':
            return httpx.Response(200, json={'access_token': 'fixture-access-token-0123456789'})
        for key, response in routes.items():
            if key in str(request.url):
                return response
        return httpx.Response(404)
    aplus = AmazonVendorAplus(AmazonConfig(PUBLIC, APP, 'fixture-client', 'fixture-secret'),
                              transport=httpx.MockTransport(handler), sleep=lambda _: None)
    aplus.authenticate(REFRESH)
    return aplus, seen


def test_search_filters_by_asin_and_link_uses_asin_set():
    records = [{'contentReferenceKey': 'k1', 'contentMetadata': {'name': 'B0TEST0001'}},
               {'contentReferenceKey': 'k2', 'contentMetadata': {'name': 'B0OTHER001'}}]
    aplus, seen = client({'/aplus/2020-11-01/contentDocuments/k1/asins': httpx.Response(200, json={}),
                          '/aplus/2020-11-01/contentDocuments': httpx.Response(200, json={'contentMetadataRecords': records})})
    found = aplus.search(ES, 'B0TEST0001')
    assert [r['contentReferenceKey'] for r in found['contentMetadataRecords']] == ['k1']
    assert seen[-1].method == 'GET'
    aplus.link(ES, 'k1', 'B0TEST0001')
    assert json.loads(seen[-1].content) == {'asinSet': ['B0TEST0001']}


def test_writes_are_never_retried():
    aplus, seen = client({'/aplus/2020-11-01/contentDocuments': httpx.Response(503, json={})})
    with pytest.raises(AmazonReadError):
        aplus.save(ES, None, {'contentDocument': {}})
    assert sum(1 for r in seen if r.method == 'POST' and r.url.host != 'api.amazon.com') == 1
