"""Operativa Vendor: pedidos, envíos e informes, solo lectura. Datos ficticios."""
import gzip
import json
import httpx
import pytest
from test_amazon_oauth import APP, PUBLIC, REFRESH, clients
from test_amazon_vendor_oauth import VBASE, pilot_environment, ready_pilot
from test_amazon_vendor_read import connect_vendor
from app.amazon_catalog import AmazonReadError
from app.amazon_provider import AmazonConfig
from app.amazon_vendor_operations import AmazonVendorOperations

ORDER = {'purchaseOrderNumber': 'PO123', 'purchaseOrderState': 'New', 'orderDetails': {
    'purchaseOrderDate': '2026-12-01T10:00:00Z', 'purchaseOrderType': 'RegularOrder',
    'sellingParty': {'partyId': 'AB1CD', 'address': {'name': 'no sale'}}, 'shipToParty': {'partyId': 'MAD4'},
    'items': [{'itemSequenceNumber': '1', 'amazonProductIdentifier': 'B0TEST0001', 'vendorProductIdentifier': '8400000000001',
               'orderedQuantity': {'amount': 12, 'unitOfMeasure': 'Eaches'}, 'netCost': {'amount': '9.50', 'currencyCode': 'EUR'}}]}}
SHIPMENT = {'vendorShipmentIdentifier': 'S-1', 'transactionType': 'New', 'buyerReferenceNumber': 'R-1',
            'currentShipmentStatus': 'Created', 'sellingParty': {'partyId': 'AB1CD'}, 'purchaseOrders': [{'purchaseOrderNumber': 'PO123'}]}


class FakeOps:
    calls = []
    failure = None

    def __init__(self, config):
        assert config.ready

    def authenticate(self, refresh):
        FakeOps.calls.append(('authenticate',))

    def purchase_orders(self, vendor_code, start, end, next_token=None):
        FakeOps.calls.append(('orders', vendor_code, (end - start).days, next_token))
        if FakeOps.failure:
            raise FakeOps.failure
        return {'orders': [], 'nextToken': None}

    def shipments(self, start, end, next_token=None):
        FakeOps.calls.append(('shipments',))
        return {'shipments': [], 'nextToken': None}

    def create_report(self, report_type, market, options, start=None, end=None):
        FakeOps.calls.append(('create', report_type, market, options, start is None))
        return 'R1'

    def report(self, report_id):
        return {'reportId': report_id, 'status': 'IN_QUEUE'}


@pytest.fixture
def fake(monkeypatch):
    FakeOps.calls, FakeOps.failure = [], None
    monkeypatch.setattr('app.amazon_vendor_operations.AmazonVendorOperations', FakeOps)
    return FakeOps


def test_reads_need_pilot_connection_and_valid_windows(environment, fake):
    env, pilot = pilot_environment(environment)
    config, google, db = env
    with clients(env) as (local, gateway, amazon):
        assert local.get(VBASE + '/purchase-orders', params={'vendorCode': 'AB1CD'}).status_code == 401
        user = ready_pilot(local, google, db, pilot)
        assert local.get(VBASE + '/purchase-orders', params={'vendorCode': 'AB1CD'}).status_code == 409
        connect_vendor(config, db, user)
        ok = local.get(VBASE + '/purchase-orders', params={'vendorCode': 'AB1CD', 'start': '2026-11-01', 'end': '2026-11-30'})
        assert ok.status_code == 200, ok.text
        assert fake.calls[-1] == ('orders', 'AB1CD', 30, None)
        for params in [{'vendorCode': 'ab1cd'}, {'vendorCode': 'AB1CD', 'start': '2026-01-01', 'end': '2026-11-30'},
                       {'vendorCode': 'AB1CD', 'start': 'ayer'}, {'vendorCode': 'AB1CD', 'start': '2026-11-30', 'end': '2026-11-01'}]:
            assert local.get(VBASE + '/purchase-orders', params=params).status_code == 400
        assert local.get(VBASE + '/shipments').status_code == 200
        created = local.post(VBASE + '/reports', json={'market': 'DE', 'reportType': 'GET_VENDOR_SALES_REPORT'})
        assert created.json() == {'reportId': 'R1'}
        assert fake.calls[-1] == ('create', 'GET_VENDOR_SALES_REPORT', 'DE', {
            'reportPeriod': 'WEEK', 'distributorView': 'MANUFACTURING', 'sellingProgram': 'RETAIL'}, False)
        local.post(VBASE + '/reports', json={'market': 'ES', 'reportType': 'GET_VENDOR_FORECASTING_REPORT'})
        assert fake.calls[-1] == ('create', 'GET_VENDOR_FORECASTING_REPORT', 'ES', {'sellingProgram': 'RETAIL'}, True)
        for bad in [{'market': 'UK', 'reportType': 'GET_VENDOR_SALES_REPORT'}, {'market': 'ES', 'reportType': 'GET_FLAT_FILE_X'},
                    {'market': 'ES', 'reportType': 'GET_VENDOR_SALES_REPORT', 'reportPeriod': 'HOUR'}]:
            assert local.post(VBASE + '/reports', json=bad).status_code == 400
        assert local.get(VBASE + '/reports/R1').json()['status'] == 'IN_QUEUE'


@pytest.mark.parametrize('status,code', [(403, 'amazon_vendor_permission'), (400, 'amazon_rejected'), (503, 'amazon_unavailable')])
def test_amazon_errors_are_plain(environment, fake, status, code):
    env, pilot = pilot_environment(environment)
    config, google, db = env
    fake.failure = AmazonReadError('vendor_orders_http_error', status)
    with clients(env) as (local, gateway, amazon):
        connect_vendor(config, db, ready_pilot(local, google, db, pilot))
        response = local.get(VBASE + '/purchase-orders', params={'vendorCode': 'AB1CD'})
        assert response.json()['error'] == code and REFRESH not in response.text


def reader(routes):
    seen = []

    def handler(request):
        seen.append(request)
        if request.url.host == 'api.amazon.com':
            return httpx.Response(200, json={'access_token': 'fixture-access-token-0123456789'})
        for key, response in routes.items():
            if key in str(request.url):
                return response
        return httpx.Response(404)
    ops = AmazonVendorOperations(AmazonConfig(PUBLIC, APP, 'fixture-client', 'fixture-secret'),
                                 transport=httpx.MockTransport(handler), sleep=lambda _: None)
    ops.authenticate(REFRESH)
    return ops, seen


def test_orders_and_shipments_are_gets_with_only_public_fields():
    from datetime import datetime, timezone
    ops, seen = reader({'/vendor/orders/v1/purchaseOrders': httpx.Response(200, json={'payload': {'orders': [ORDER], 'pagination': {'nextToken': 'n2'}}}),
                        '/vendor/shipping/v1/shipments': httpx.Response(200, json={'payload': {'shipments': [SHIPMENT]}})})
    start, end = datetime(2026, 11, 1, tzinfo=timezone.utc), datetime(2026, 11, 8, tzinfo=timezone.utc)
    orders = ops.purchase_orders('AB1CD', start, end)
    assert orders['nextToken'] == 'n2'
    assert orders['orders'][0]['items'][0] == {'asin': 'B0TEST0001', 'vendorSku': '8400000000001',
                                               'quantity': {'amount': 12, 'unit': 'Eaches'}, 'netCost': {'amount': '9.50', 'unit': 'EUR'}}
    assert 'no sale' not in json.dumps(orders)
    assert dict(seen[-1].url.params)['orderingVendorCode'] == 'AB1CD'
    assert ops.shipments(start, end)['shipments'][0]['purchaseOrders'] == ['PO123']
    assert all(r.method in ('GET', 'POST') and (r.method == 'GET' or r.url.host == 'api.amazon.com') for r in seen)


def test_done_report_downloads_gzip_document_and_trims_rows(monkeypatch):
    monkeypatch.setattr('app.amazon_vendor_operations.MAX_ROWS', 2)
    body = gzip.compress(json.dumps({'reportSpecification': {'reportType': 'GET_VENDOR_SALES_REPORT'},
                                     'salesByAsin': [{'asin': 'A'}, {'asin': 'B'}, {'asin': 'C'}]}).encode())
    ops, seen = reader({
        '/reports/2021-06-30/reports/R1': httpx.Response(200, json={'reportId': 'R1', 'processingStatus': 'DONE', 'reportDocumentId': 'D1'}),
        '/reports/2021-06-30/documents/D1': httpx.Response(200, json={'url': 'https://bucket.s3.amazonaws.com/doc', 'compressionAlgorithm': 'GZIP'}),
        'bucket.s3.amazonaws.com': httpx.Response(200, content=body)})
    result = ops.report('R1')
    assert result['status'] == 'DONE'
    assert result['document']['tables']['salesByAsin'] == {'total': 3, 'rows': [{'asin': 'A'}, {'asin': 'B'}]}
    assert 'x-amz-access-token' not in seen[-1].headers


def test_report_document_url_must_be_amazon_s3():
    ops, _ = reader({'/reports/2021-06-30/documents/D1': httpx.Response(200, json={'url': 'https://evil.example.test/doc'})})
    with pytest.raises(AmazonReadError):
        ops.report_document('D1')
