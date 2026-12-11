"""EDI Vendor: el fichero de stock y precios se prepara para revisarlo y no se envía."""
from datetime import datetime, timezone
import pytest
from fastapi import HTTPException
from test_amazon_oauth import clients
from test_amazon_vendor_oauth import VBASE, pilot_environment, ready_pilot
from app.amazon_vendor_edi import FeedRequest, build_feed, gtin_ok

ROW = {'ean': '8400000000017', 'sku': 'UON-KIT-01', 'title': 'Make It | Possible', 'qty_on_hand': 12, 'price': '34,90'}


def test_feed_keeps_the_previous_format():
    feed = build_feed(FeedRequest(vendorCode='1Z9NZ', rows=[ROW]), datetime(2026, 12, 11, tzinfo=timezone.utc))
    assert feed['fileName'] == 'RETAIL_FEED_1Z9NZ_20261211_01.TXT' and feed['sent'] is False
    header, line = feed['content'].splitlines()
    assert header.startswith('ISBN|EAN|VENDOR_STOCK_ID|TITLE|QTY_ON_HAND')
    assert line == '|8400000000017|UON-KIT-01|Make It Possible|12|34.90|34.90|||EUR'


@pytest.mark.parametrize('change', [{'ean': '8400000000018'}, {'sku': ''}, {'qty_on_hand': -1}, {'price': 'gratis'}])
def test_bad_rows_are_refused(change):
    with pytest.raises(HTTPException):
        build_feed(FeedRequest(vendorCode='1Z9NZ', rows=[{**ROW, **change}]))


def test_repeated_ean_and_bad_vendor_code_are_refused():
    with pytest.raises(HTTPException):
        build_feed(FeedRequest(vendorCode='1Z9NZ', rows=[ROW, ROW]))
    with pytest.raises(HTTPException):
        build_feed(FeedRequest(vendorCode='1z9nz', rows=[ROW]))
    assert gtin_ok('4006381333931') and not gtin_ok('4006381333932')


def test_preview_needs_a_pilot_session(environment):
    env, pilot = pilot_environment(environment)
    config, google, db = env
    body = {'vendorCode': '1Z9NZ', 'rows': [ROW]}
    with clients(env) as (local, gateway, amazon):
        assert local.post(VBASE + '/edi/retail-feed/preview', json=body).status_code == 401
        ready_pilot(local, google, db, pilot)
        response = local.post(VBASE + '/edi/retail-feed/preview', json=body)
        assert response.status_code == 200 and response.json()['rows'] == 1
