from types import SimpleNamespace

from app.admin_customers import recommend_profile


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
