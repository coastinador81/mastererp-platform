"""Logística Vendor: etiquetas y estados abiertos; ASN y confirmaciones cerrados sin el fichero del dueño."""
from dataclasses import replace
import json
import httpx
import pytest
from test_amazon_oauth import APP, PUBLIC, REFRESH, clients
from test_amazon_vendor_oauth import VBASE, pilot_environment, ready_pilot
from test_amazon_vendor_read import connect_vendor
from app.amazon_catalog import AmazonReadError
from app.amazon_provider import AmazonConfig
from app.amazon_vendor_listing import PUBLISH_FLAG
from app.amazon_vendor_logistics import AmazonVendorLogistics

LBASE = VBASE + '/logistics'
ASN = {'shipmentConfirmations': [{'shipmentIdentifier': 'S-1', 'shipmentConfirmationType': 'Original',
                                  'shipmentConfirmationDate': '2026-12-01T10:00:00Z', 'sellingParty': {'partyId': 'AB1CD'},
                                  'shipFromParty': {'partyId': 'AB1CD'}, 'shipToParty': {'partyId': 'MAD4'},
                                  'shippedItems': [{'itemSequenceNumber': '1'}]}]}
LABEL = {'labelCreateDateTime': '2026-12-01T10:00:00Z',
         'shipmentInformation': {'buyerReferenceNumber': 'ARN1', 'warehouseId': 'MAD4', 'totalLabelCount': 1,
                                 'vendorDetails': {'vendorShipmentIdentifier': 'S-1', 'sellingParty': {'partyId': 'AB1CD',
                                                                                                    'address': {'name': 'no sale'}}}},
         'labelData': [{'labelSequenceNumber': 1, 'labelFormat': 'PDF', 'carrierCode': 'UPS', 'trackingId': 'T1',
                        'label': 'JVBERi0x'}]}


class FakeLogistics:
    calls = []

    def __init__(self, config):
        assert config.ready

    def authenticate(self, refresh):
        FakeLogistics.calls.append(('authenticate',))

    def labels(self, start, end, shipment_id=None, reference=None, next_token=None):
        FakeLogistics.calls.append(('labels', (end - start).days, shipment_id))
        return {'labels': [], 'nextToken': None}

    def order_status(self, vendor_code, start, end, number=None, next_token=None):
        FakeLogistics.calls.append(('status', vendor_code, number))
        return {'orders': [], 'nextToken': None}

    def transaction(self, transaction_id):
        return {'transactionId': transaction_id, 'status': 'Processing', 'errors': []}

    def send(self, kind, body):
        FakeLogistics.calls.append(('send', kind))
        return {'transactionId': 'tx-1'}


@pytest.fixture
def fake(monkeypatch):
    FakeLogistics.calls = []
    monkeypatch.setattr('app.amazon_vendor_logistics.AmazonVendorLogistics', FakeLogistics)
    return FakeLogistics


def test_reads_open_and_writes_closed_without_owner_flag(environment, fake):
    env, pilot = pilot_environment(environment)
    config, google, db = env
    with clients(env) as (local, gateway, amazon):
        assert local.get(LBASE + '/labels').status_code == 401
        user = ready_pilot(local, google, db, pilot)
        assert local.get(LBASE + '/labels').status_code == 409
        connect_vendor(config, db, user)
        ok = local.get(LBASE + '/labels', params={'start': '2026-11-01', 'end': '2026-11-10', 'shipmentId': 'S-1'})
        assert ok.status_code == 200, ok.text
        assert fake.calls[-1] == ('labels', 10, 'S-1')
        assert local.get(LBASE + '/order-status', params={'vendorCode': 'AB1CD', 'purchaseOrderNumber': 'PO123'}).status_code == 200
        assert fake.calls[-1] == ('status', 'AB1CD', 'PO123')
        assert local.get(LBASE + '/transactions/tx-1').json()['status'] == 'Processing'
        for path, params in [('/labels', {'shipmentId': 'a b'}), ('/order-status', {'vendorCode': 'ab'}),
                             ('/labels', {'start': '2026-01-01', 'end': '2026-11-30'})]:
            assert local.get(LBASE + path, params=params).status_code == 400
        assert local.get(LBASE + '/write-status').json() == {'writeEnabled': False}
        before = len(fake.calls)
        for path in ('/acknowledgements', '/shipment-confirmations', '/shipments'):
            response = local.post(LBASE + path, json=ASN)
            assert response.status_code == 403 and response.json()['error'] == 'publish_disabled'
        assert len(fake.calls) == before


def test_writes_with_owner_flag_check_required_fields(environment, fake, tmp_path):
    (tmp_path / PUBLISH_FLAG).write_text('')
    env, pilot = pilot_environment(environment)
    config, google, db = env
    env = (replace(config, secrets_directory=str(tmp_path)), google, db)
    with clients(env) as (local, gateway, amazon):
        connect_vendor(config, db, ready_pilot(local, google, db, pilot))
        assert local.post(LBASE + '/shipment-confirmations', json=ASN).json() == {'transactionId': 'tx-1'}
        assert fake.calls[-1] == ('send', 'shipment-confirmations')
        bad = {'shipmentConfirmations': [{'shipmentIdentifier': 'S-1'}]}
        assert local.post(LBASE + '/shipment-confirmations', json=bad).status_code == 400
        assert local.post(LBASE + '/shipments', json=ASN).status_code == 400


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
    logistics = AmazonVendorLogistics(AmazonConfig(PUBLIC, APP, 'fixture-client', 'fixture-secret'),
                                      transport=httpx.MockTransport(handler), sleep=lambda _: None)
    logistics.authenticate(REFRESH)
    return logistics, seen


def test_labels_keep_pdf_and_drop_addresses():
    from datetime import datetime, timezone
    logistics, seen = client({'/vendor/shipping/v1/transportLabels': httpx.Response(200, json={
        'payload': {'transportLabels': [LABEL], 'pagination': {'nextToken': 'n2'}}})})
    start, end = datetime(2026, 11, 1, tzinfo=timezone.utc), datetime(2026, 11, 8, tzinfo=timezone.utc)
    result = logistics.labels(start, end, 'S-1')
    entry = result['labels'][0]
    assert result['nextToken'] == 'n2' and entry['shipmentId'] == 'S-1' and entry['vendorCode'] == 'AB1CD'
    assert entry['labels'] == [{'sequence': 1, 'format': 'PDF', 'carrier': 'UPS', 'trackingId': 'T1', 'label': 'JVBERi0x'}]
    assert 'no sale' not in json.dumps(result)
    assert dict(seen[-1].url.params)['vendorShipmentIdentifier'] == 'S-1' and seen[-1].method == 'GET'


def test_asn_is_sent_once_and_never_retried():
    logistics, seen = client({'/vendor/shipping/v1/shipmentConfirmations': httpx.Response(503, json={})})
    with pytest.raises(AmazonReadError):
        logistics.send('shipment-confirmations', ASN)
    assert sum(1 for r in seen if r.method == 'POST' and r.url.host != 'api.amazon.com') == 1
    ok, seen = client({'/vendor/shipping/v1/shipmentConfirmations': httpx.Response(202, json={'payload': {'transactionId': 'tx-9'}})})
    assert ok.send('shipment-confirmations', ASN) == {'transactionId': 'tx-9'}
