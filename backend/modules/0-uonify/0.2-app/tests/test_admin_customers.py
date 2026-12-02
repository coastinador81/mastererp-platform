from types import SimpleNamespace

from app.admin_customers import _storefront_ready, recommend_profile


def assessment(**changes):
    values = {
        'monthlyOrders': 500, 'skuCount': 1_000, 'storeCount': 1,
        'nodeCount': 1, 'integrationCount': 1, 'concurrentUsers': 5,
        'annualGrowthPercent': 20, 'requiresDedicatedIsolation': False,
        'requiresAdvancedReporting': False,
    }
    values.update(changes)
    return SimpleNamespace(**values)


def test_standard_when_load_and_modules_are_compatible():
    profile, reasons = recommend_profile(['digital_sales.ecommerce'], assessment())
    assert profile == 'STANDARD_SERVERLESS'
    assert len(reasons) == 1


def test_finance_forces_relational():
    profile, reasons = recommend_profile(['digital_sales.ecommerce', 'erp.finance'], assessment())
    assert profile == 'SCALE_RELATIONAL'
    assert any('Finanzas' in reason for reason in reasons)


def test_capacity_signals_accumulate_relational_reasons():
    profile, reasons = recommend_profile(
        ['digital_sales.ecommerce'],
        assessment(monthlyOrders=30_000, skuCount=100_000, concurrentUsers=100,
                   integrationCount=5, annualGrowthPercent=100,
                   requiresDedicatedIsolation=True, requiresAdvancedReporting=True),
    )
    assert profile == 'SCALE_RELATIONAL'
    assert len(reasons) == 7


def test_storefront_verification_uses_domain_and_tenant(monkeypatch):
    seen = {}

    class Response:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

    def open_request(request, timeout):
        seen['url'] = request.full_url
        seen['tenant'] = request.headers['X-tenant-id']
        seen['timeout'] = timeout
        return Response()

    monkeypatch.setattr('app.admin_customers.urlopen', open_request)
    assert _storefront_ready('https://storefront-api.example', 'shop.example', 'tenant-1')
    assert seen == {'url': 'https://storefront-api.example/v1/storefront/catalog?domain=shop.example&limit=1',
                    'tenant': 'tenant-1', 'timeout': 5}


def test_storefront_verification_fails_closed_without_api():
    assert not _storefront_ready('', 'shop.example', 'tenant-1')


def test_storefront_verification_does_not_activate_on_non_success(monkeypatch):
    class Response:
        status = 503

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

    monkeypatch.setattr('app.admin_customers.urlopen', lambda *_args, **_kwargs: Response())
    assert not _storefront_ready('https://storefront-api.example', 'shop.example', 'tenant-1')
