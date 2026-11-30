import json
import re
from uuid import uuid4

from tenant_security.http import HttpError
from tenant_onboarding.services import deployments, tenants

MODULES = frozenset({'digital_sales.ecommerce', 'erp.catalog', 'erp.inventory',
                     'erp.operations', 'erp.finance', 'erp.transport', 'crm',
                     'marketing', 'productivity', 'pos', 'services', 'agent_center', 'studio'})


def create_customer(conn, auth, principal_id, payload):
    reference = str(payload.get('customer_ref', '')).strip()
    name = str(payload.get('company_name', '')).strip()
    country = str(payload.get('country_code', '')).strip().upper()
    currency = str(payload.get('base_currency_code', '')).strip().upper()
    timezone = str(payload.get('timezone', '')).strip()
    modules = payload.get('modules')
    key = str(payload.get('idempotency_key', '')).strip()
    if (not re.fullmatch(r'acc_[a-z0-9]{12,40}', reference) or not 2 <= len(name) <= 150
            or not re.fullmatch(r'[A-Z]{2}', country) or not re.fullmatch(r'[A-Z]{3}', currency)
            or not 1 <= len(timezone) <= 60 or not isinstance(modules, list)
            or not modules or len(modules) > 20 or set(modules) - MODULES
            or not 8 <= len(key) <= 128):
        raise HttpError(400, 'Invalid customer creation request', code='invalid_request')
    slug = reference.replace('_', '-')
    tenant = tenants.create_tenant(conn, auth, {'code': reference, 'slug': slug, 'name': name,
        'tenant_type': 'business', 'idempotency_key': key})['tenant']
    tenant_id = tenant['id']
    conn.execute("SELECT set_config('app.current_tenant_id',%s,true)", (str(tenant_id),))
    company_id = conn.execute(
        "SELECT organizacion.register_company_once(%s,%s,%s,%s,%s,NULL) AS id",
        (key + ':company', name, country, currency, timezone)).fetchone()['id']
    conn.execute("""INSERT INTO plataforma.tenant_modules(tenant_id,module_id,status)
        SELECT %s,id,'selected' FROM plataforma.modules
        WHERE code IN (SELECT jsonb_array_elements_text(%s::jsonb))
        ON CONFLICT(tenant_id,module_id) DO NOTHING""", (tenant_id, json.dumps(modules)))
    found = conn.execute("""SELECT count(*) AS amount FROM plataforma.tenant_modules tm
        JOIN plataforma.modules m ON m.id=tm.module_id WHERE tm.tenant_id=%s
        AND m.code IN (SELECT jsonb_array_elements_text(%s::jsonb))""",
        (tenant_id, json.dumps(modules))).fetchone()['amount']
    if found != len(set(modules)):
        raise HttpError(409, 'One or more contracted modules are unavailable', code='module_unavailable')
    installation = deployments.create_installation(conn, auth, tenant_id, {
        'installation_ref': reference + '-dev', 'environment': 'DEV', 'region': 'us-west-1',
        'foundation_version': '1', 'source_release': 'dev'})['installation']
    conn.execute('SELECT plataforma.grant_new_tenant_control(%s,%s)', (principal_id, tenant_id))
    return {'customer_ref': reference, 'tenant_id': str(tenant_id), 'company_id': str(company_id),
            'installation_id': str(installation['id']), 'status': 'ASSESSMENT_READY'}
