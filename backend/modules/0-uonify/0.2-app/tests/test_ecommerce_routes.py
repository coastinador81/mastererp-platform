import json
from contextlib import nullcontext
from unittest.mock import Mock
from uuid import uuid4
import httpx
import pytest

from conftest import client_for
from test_mastererp_connection import BASE, COMPANY, OTHER_COMPANY, TENANT, connect, ready
from test_mastererp_connection import erp  # noqa: F401
from app import ecommerce_routes, mastererp_api


@pytest.fixture(autouse=True)
def canonical_directory(erp, monkeypatch):
    # The proxy and directory use separate clients; both must stay off the network.
    monkeypatch.setattr(mastererp_api, 'http_client',
                        lambda: httpx.Client(transport=httpx.MockTransport(erp.handle)))


def test_inventory_reads_and_stock_adjustment_keep_permissions_scope_and_idempotency(environment, erp, monkeypatch):
    config, google, db = environment
    erp.contexts[TENANT] = (['digital_sales.ecommerce', 'erp.catalog'], [{'id': COMPANY, 'name': 'Stock'}])
    erp.permissions = ['catalog.inventory.read', 'operations.nodes.read']
    upstream = Mock()
    upstream.request.return_value = httpx.Response(200, json={'items': []})
    monkeypatch.setattr(ecommerce_routes, 'http_client', lambda: nullcontext(upstream))
    headers = {'X-Tenant-Id': TENANT, 'Idempotency-Key': 'inventory-adjustment-test'}
    node, product = str(uuid4()), str(uuid4())
    base = f'/api/ecommerce/v1/companies/{COMPANY}'
    stock = base + f'/nodes/{node}/inventory/{product}/stock'
    with client_for(config, google) as client:
        ready(client, google, db)
        connect(client, erp)
        assert client.get(base + '/nodes', headers=headers).status_code == 200
        assert client.get(base + f'/nodes/{node}/inventory', headers=headers).status_code == 200
        upstream.request.reset_mock()
        assert client.put(stock, headers=headers, json={'stock': 4}).status_code == 403
        assert client.post(stock, headers=headers, json={}).status_code == 404
        assert client.get(base.replace(COMPANY, OTHER_COMPANY) + '/nodes', headers=headers).status_code == 409
        erp.permissions.remove('operations.nodes.read')
        assert client.get(base + '/nodes', headers=headers).status_code == 403
        upstream.request.assert_not_called()
        erp.permissions.extend(['operations.nodes.read', 'catalog.inventory.write'])
        upstream.request.return_value = httpx.Response(409, json={'error': {'code': 'version_conflict'}})
        body = {'stock': 4, 'version': 1, 'reason': 'Conteo de prueba'}
        assert client.put(stock, headers={**headers, 'Origin': 'https://other.example'}, json=body).status_code == 403
        upstream.request.assert_not_called()
        response = client.put(stock, headers=headers, json=body)
        assert response.status_code == 409 and response.json()['error']['code'] == 'version_conflict'
        args, options = upstream.request.call_args
        assert args[0] == 'PUT' and args[1].endswith(f'/nodes/{node}/inventory/{product}/stock')
        assert options['headers']['Idempotency-Key'] == headers['Idempotency-Key']
        assert json.loads(options['content']) == body


def test_exchange_rate_is_read_only_and_requires_the_current_ecommerce_company(environment, erp, monkeypatch):
    config, google, db = environment
    erp.contexts[TENANT] = (['digital_sales.ecommerce'], [{'id': COMPANY, 'name': 'Ecommerce'}])
    erp.permissions = ['operations.orders.read']
    upstream = Mock()
    upstream.request.return_value = httpx.Response(200, json={'rate': '440', 'source': 'bcv.today'})
    monkeypatch.setattr(ecommerce_routes, 'http_client', lambda: nullcontext(upstream))
    path = '/api/ecommerce/v1/exchange-rates/current'
    headers = {'X-Tenant-Id': TENANT, 'X-Ecommerce-Company-Id': COMPANY}
    with client_for(config, google) as client:
        ready(client, google, db)
        connect(client, erp)
        assert client.get(path, headers={**headers, 'X-Ecommerce-Company-Id': OTHER_COMPANY}).status_code == 409
        assert client.post(path, headers=headers, json={}).status_code == 404
        upstream.request.assert_not_called()
        response = client.get(path, headers=headers)
        assert response.status_code == 200 and response.json()['rate'] == '440'
        assert response.headers['cache-control'] == 'no-store'
        assert upstream.request.call_args.args[1].endswith('/v1/exchange-rates/current')


def test_company_metadata_for_currency_badge_is_filtered_from_the_canonical_context(environment, erp):
    config, google, db = environment
    erp.contexts[TENANT] = (['digital_sales.ecommerce'], [{
        'id': COMPANY, 'name': 'Venezuela', 'country_code': 've', 'base_currency_code': 'ves',
        'private_field': 'not-for-browser',
    }])
    erp.permissions = ['operations.orders.read']
    with client_for(config, google) as client:
        ready(client, google, db)
        connect(client, erp)
        assert client.get(BASE).json()['connection']['companies'] == [{
            'id': COMPANY, 'name': 'Venezuela', 'country_code': 'VE', 'base_currency_code': 'VES',
        }]


def test_orders_read_requires_current_context_and_permission(environment, erp, monkeypatch):
    config, google, db = environment
    erp.contexts[TENANT] = (['digital_sales.ecommerce'], [{'id': COMPANY, 'name': 'Solo Ecommerce'}])
    erp.permissions = ['operations.orders.read']
    order_id = str(uuid4())
    calls = []
    switch_to = None

    def read(config, credential, order_id=None, filters=None):
        calls.append((credential.tenant_id, credential.company_id, order_id, filters))
        if switch_to:
            with db.connect() as connection:
                connection.execute('UPDATE erp_connections SET company_id=%s WHERE tenant_id=%s',
                                   (switch_to, TENANT))
        return {'id': order_id, 'payment_snapshot': {
            'currency': 'USD', 'amountUSD': '1.18', 'amountVES': '440', 'status': 'PAID',
        }} if order_id else {'items': []}

    monkeypatch.setattr(ecommerce_routes, 'read_orders', read)
    monkeypatch.setattr(ecommerce_routes, 'spaces', lambda config, credential, tenant: {
        'context': {'modules': erp.contexts[tenant][0], 'companies': erp.contexts[tenant][1],
                    'permissions': erp.permissions},
    })
    path = f'/api/ecommerce/v1/companies/{COMPANY}/orders'
    headers = {'X-Tenant-Id': TENANT}
    with client_for(config, google) as client:
        ready(client, google, db)
        connect(client, erp)
        assert client.get(path + '?limit=10', headers=headers).json() == {'items': []}
        assert client.get(path + '/' + order_id, headers=headers).json() == {
            'id': order_id, 'payment_snapshot': {
                'currency': 'USD', 'status': 'PAID', 'amounts_by_currency': {'USD': '1.18', 'VES': '440'},
            },
        }
        assert client.post(path, headers=headers, json={}).status_code == 405
        assert client.get(path, headers={'X-Tenant-Id': str(uuid4())}).status_code == 409
        switch_to = OTHER_COMPANY
        assert client.get(path + '/' + order_id, headers=headers).status_code == 409
        assert client.post(BASE + '/selection', json={'tenantId': TENANT, 'companyId': COMPANY}).status_code == 200
        erp.permissions = []
        response = client.get(path, headers=headers)
        assert response.status_code == 403
        assert response.headers['cache-control'] == 'no-store'
        assert client.get(BASE).json()['connection']['companies'] == []
    assert calls == [(TENANT, COMPANY, None, {'limit': '10'}), (TENANT, COMPANY, order_id, None),
                     (TENANT, COMPANY, order_id, None)]


def test_operations_preserve_canonical_response_and_scope(environment, erp, monkeypatch):
    from contextlib import nullcontext
    from unittest.mock import Mock

    import httpx

    config, google, db = environment
    erp.contexts[TENANT] = (
        ['digital_sales.ecommerce', 'erp.operations'], [{'id': COMPANY, 'name': 'Ecommerce'}],
    )
    erp.permissions = ['operations.orders.read', 'operations.nodes.read']
    upstream = Mock()
    upstream.request.return_value = httpx.Response(
        403, json={'error': {'code': 'forbidden', 'message': 'Permiso insuficiente'}},
    )
    monkeypatch.setattr(ecommerce_routes, 'http_client', lambda: nullcontext(upstream))
    headers = {'X-Tenant-Id': TENANT, 'Idempotency-Key': 'node-create-qa'}
    base = f'/api/ecommerce/v1/companies/{COMPANY}'
    with client_for(config, google) as client:
        ready(client, google, db)
        connect(client, erp)
        assert client.post(base + '/nodes', headers={**headers, 'Origin': 'https://other.example'}, json={}).status_code == 403
        assert client.post(base.replace(COMPANY, OTHER_COMPANY) + '/nodes', headers=headers, json={}).status_code == 409
        assert client.post(base + '/drivers', headers=headers, json={}).status_code == 404
        upstream.request.assert_not_called()
        response = client.post(base + '/nodes', headers=headers, json={'name': 'QA'})
        assert response.status_code == 403
        assert response.json()['error']['code'] == 'forbidden'
        assert response.json()['message'] == 'Permiso insuficiente'
        assert response.headers['cache-control'] == 'no-store'
        args, kwargs = upstream.request.call_args
        assert args[0] == 'POST'
        assert args[1].endswith(f'/v1/companies/{COMPANY}/nodes')
        assert kwargs['headers']['X-Tenant-Id'] == TENANT
        assert kwargs['headers']['Idempotency-Key'] == 'node-create-qa'


def test_store_operations_use_ecommerce_permissions_and_selected_company(environment, erp, monkeypatch):
    from contextlib import nullcontext
    from unittest.mock import Mock

    import httpx

    config, google, db = environment
    erp.contexts[TENANT] = (['digital_sales.ecommerce'], [{'id': COMPANY, 'name': 'Ecommerce'}])
    erp.permissions = ['digital_sales.ecommerce.read']
    upstream = Mock()
    upstream.request.return_value = httpx.Response(200, json={'items': []})
    monkeypatch.setattr(ecommerce_routes, 'http_client', lambda: nullcontext(upstream))
    headers = {'X-Tenant-Id': TENANT}
    base = f'/api/ecommerce/v1/companies/{COMPANY}'
    store_id = str(uuid4())
    with client_for(config, google) as client:
        ready(client, google, db)
        connect(client, erp)
        assert client.get(base + '/stores/payment-providers', headers=headers).status_code == 200
        assert client.get(base + '/delivery-methods?active=true&limit=100', headers=headers).status_code == 200
        assert upstream.request.call_args.kwargs['params'] == [('active', 'true'), ('limit', '100')]
        upstream.reset_mock()
        assert client.put(base + f'/stores/{store_id}/delivery-methods', headers=headers, json={'items': []}).status_code == 403
        assert client.get(base.replace(COMPANY, OTHER_COMPANY) + '/stores', headers=headers).status_code == 409
        assert client.post(base + f'/stores/{store_id}/invitations', headers=headers, json={}).status_code == 404
        upstream.request.assert_not_called()
        erp.permissions.append('digital_sales.ecommerce.write')
        assert client.put(base + f'/stores/{store_id}/delivery-methods', headers=headers, json={'items': []}).status_code == 200
        assert upstream.request.call_args.args[0] == 'PUT'
        assert upstream.request.call_args.args[1].endswith(f'/v1/companies/{COMPANY}/stores/{store_id}/delivery-methods')


def test_catalog_passes_only_supported_routes_for_active_company(environment, erp, monkeypatch):
    from contextlib import nullcontext
    from unittest.mock import Mock

    import httpx

    config, google, db = environment
    erp.contexts[TENANT] = (['digital_sales.ecommerce', 'erp.catalog'], [{'id': COMPANY, 'name': 'Ecommerce'}])
    erp.permissions = ['catalog.categories.read']
    upstream = Mock()
    upstream.request.side_effect = [
        httpx.Response(200, json={'items': []}),
        httpx.Response(403, json={'error': {'code': 'forbidden', 'message': 'Permiso insuficiente'}}),
    ]
    monkeypatch.setattr(ecommerce_routes, 'http_client', lambda: nullcontext(upstream))
    headers = {'X-Tenant-Id': TENANT, 'X-Ecommerce-Company-Id': COMPANY}
    base = '/api/ecommerce/v1/catalog/categories'
    with client_for(config, google) as client:
        ready(client, google, db)
        connect(client, erp)
        assert client.get(base, headers={**headers, 'X-Ecommerce-Company-Id': OTHER_COMPANY}).status_code == 409
        assert client.get(base + '/bebidas/private', headers=headers).status_code == 404
        assert client.patch(base + '/bebidas', headers={**headers, 'Origin': 'https://other.example'}, json={}).status_code == 403
        upstream.request.assert_not_called()
        assert client.get(base + '?limit=15', headers=headers).status_code == 200
        assert client.patch(base + '/bebidas', headers=headers, json={'version': 1}).status_code == 403
        assert upstream.request.call_args.args[1].endswith('/v1/catalog/categories/bebidas')


def test_nexus_proxy_is_scoped_and_does_not_require_ecommerce(environment, erp, monkeypatch):
    config, google, db = environment
    erp.contexts[TENANT] = (['uonify.core'], [{'id': COMPANY, 'name': 'Nexus'}])
    erp.permissions = ['uonify.connections.manage']
    upstream = Mock()
    upstream.request.return_value = httpx.Response(200, json={'status': 'DISCONNECTED'})
    monkeypatch.setattr(ecommerce_routes, 'http_client', lambda: nullcontext(upstream))
    base = f'/api/nexus/v1/companies/{COMPANY}/nexus/payment-providers'
    headers = {'X-Tenant-Id': TENANT, 'Idempotency-Key': 'nexus-test-review'}
    with client_for(config, google) as client:
        ready(client, google, db)
        connect(client, erp)
        response = client.get(base + '/stripe/connection', headers=headers)
        assert response.status_code == 200, response.text
        assert upstream.request.call_args.kwargs['timeout'] == 20.0
        assert client.post(base + '/stripe/onboarding', headers=headers, json={'setup_mode': 'CREATE_NEW'}).status_code == 200
        assert upstream.request.call_args.kwargs['headers']['Idempotency-Key'] == headers['Idempotency-Key']
        upstream.request.reset_mock()
        assert client.get(base.replace(COMPANY, OTHER_COMPANY), headers=headers).status_code == 409
        assert client.post(base + '/webhooks', headers=headers, json={}).status_code == 404
        assert client.post(base + '/stripe/onboarding', headers={**headers, 'Origin': 'https://other.example'}, json={}).status_code == 403
        erp.permissions = []
        assert client.get(base, headers=headers).status_code == 403
        upstream.request.assert_not_called()
