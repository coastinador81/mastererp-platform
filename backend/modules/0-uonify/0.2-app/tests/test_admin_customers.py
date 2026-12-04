from types import SimpleNamespace

from app.admin_customers import _storefront_ready, recommend_profile
from app.installation_profile import POLICY_VERSION, evaluate_installation
from app.mastererp_control import ControlPlaneUnavailable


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
    assert len(reasons) == 6


def test_integrations_and_legacy_reporting_do_not_choose_storage_profile():
    result = evaluate_installation(
        ['digital_sales.ecommerce'],
        assessment(integrationCount=50, requiresAdvancedReporting=True),
    )
    assert result.profile == 'STANDARD_SERVERLESS'
    assert result.isolation == 'POOLED'
    assert not result.review_required
    assert result.policy_version == POLICY_VERSION


def test_dedicated_isolation_requires_review_without_forcing_relational():
    result = evaluate_installation(
        ['digital_sales.ecommerce'], assessment(requiresDedicatedIsolation=True))
    assert result.profile == 'STANDARD_SERVERLESS'
    assert result.isolation == 'DEDICATED'
    assert result.review_required
    assert result.blockers


def test_storefront_verification_uses_domain_and_tenant(monkeypatch):
    seen = {}

    def request(method, path, **context):
        seen.update(method=method, path=path, **context)
        return 200, {'active': True}

    monkeypatch.setattr('app.admin_customers.control_request', request)
    assert _storefront_ready('shop.example', 'tenant-1', 'admin-1')
    assert seen == {
        'method': 'GET', 'path': '/v1/storefront-domains/shop.example/verify',
        'admin_id': 'admin-1', 'tenant_id': 'tenant-1',
    }


def test_storefront_verification_fails_closed_when_control_plane_is_unavailable(monkeypatch):
    def unavailable(*_args, **_kwargs):
        raise ControlPlaneUnavailable('control_plane_unavailable')
    monkeypatch.setattr('app.admin_customers.control_request', unavailable)
    assert not _storefront_ready('shop.example', 'tenant-1', 'admin-1')


def test_storefront_verification_does_not_activate_on_non_success(monkeypatch):
    monkeypatch.setattr('app.admin_customers.control_request',
                        lambda *_args, **_kwargs: (200, {'active': False}))
    assert not _storefront_ready('shop.example', 'tenant-1', 'admin-1')
