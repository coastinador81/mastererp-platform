import json
import re
from uuid import uuid4

from tenant_security.http import HttpError
from tenant_onboarding.services import deployments, tenants
from tenant_onboarding.services.provisioning import provision_tenant

MODULES = frozenset({'digital_sales.ecommerce', 'erp.catalog', 'erp.inventory',
                     'erp.operations', 'erp.finance', 'erp.transport', 'crm',
                     'marketing', 'productivity', 'pos', 'services', 'agent_center', 'studio'})


def create_customer(conn, auth, principal_id, payload):
    reference = str(payload.get('customer_ref', '')).strip()
    name = str(payload.get('company_name', '')).strip()
    country = str(payload.get('country_code', '')).strip().upper()
    currency = str(payload.get('base_currency_code', '')).strip().upper()
    timezone = str(payload.get('timezone', '')).strip()
    locale = payload.get('locale')
    domain = str(payload.get('storefront_domain') or '').strip().lower()
    modules = payload.get('modules')
    key = str(payload.get('idempotency_key', '')).strip()
    if (not re.fullmatch(r'acc_[a-z0-9]{12,40}', reference) or not 2 <= len(name) <= 150
            or not re.fullmatch(r'[A-Z]{2}', country) or not re.fullmatch(r'[A-Z]{3}', currency)
            or not 1 <= len(timezone) <= 60 or (locale is not None and (
                not isinstance(locale, str) or not re.fullmatch(r'[a-z]{2}-[A-Z]{2}', locale)))
            or not isinstance(modules, list)
            or not modules or len(modules) > 20 or set(modules) - MODULES
            or (domain and not re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+', domain))
            or ('digital_sales.ecommerce' in modules and not domain)
            or not 8 <= len(key) <= 128):
        raise HttpError(400, 'Invalid customer creation request', code='invalid_request')
    selected_modules = list(dict.fromkeys(modules + (
        ['erp.operations'] if set(modules) & {'digital_sales.ecommerce', 'erp.inventory', 'erp.transport'} else [])))
    slug = reference.replace('_', '-')
    tenant = tenants.create_tenant(conn, auth, {'code': reference, 'slug': slug, 'name': name,
        'tenant_type': 'business', 'idempotency_key': key, 'locale': locale,
        'country_code': country, 'timezone': timezone})['tenant']
    tenant_id = tenant['id']
    conn.execute("SELECT set_config('app.current_tenant_id',%s,true)", (str(tenant_id),))
    company_id = conn.execute(
        "SELECT organizacion.register_company_once(%s,%s,%s,%s,%s,NULL) AS id",
        (key + ':company', name, country, currency, timezone)).fetchone()['id']
    conn.execute("""INSERT INTO plataforma.tenant_modules(tenant_id,module_id,status)
        SELECT %s,id,'selected' FROM plataforma.modules
        WHERE code IN (SELECT jsonb_array_elements_text(%s::jsonb))
        ON CONFLICT(tenant_id,module_id) DO NOTHING""", (tenant_id, json.dumps(selected_modules)))
    found = conn.execute("""SELECT count(*) AS amount FROM plataforma.tenant_modules tm
        JOIN plataforma.modules m ON m.id=tm.module_id WHERE tm.tenant_id=%s
        AND m.code IN (SELECT jsonb_array_elements_text(%s::jsonb))""",
        (tenant_id, json.dumps(selected_modules))).fetchone()['amount']
    if found != len(set(selected_modules)):
        raise HttpError(409, 'One or more contracted modules are unavailable', code='module_unavailable')
    installation = deployments.create_installation(conn, auth, tenant_id, {
        'installation_ref': reference + '-dev', 'environment': 'DEV', 'region': 'us-west-1',
        'foundation_version': '1', 'source_release': 'dev'})['installation']
    conn.execute('SELECT plataforma.grant_new_tenant_control(%s,%s)', (principal_id, tenant_id))
    # The customer-creation request is already idempotent. Avoid the legacy
    # provisioner cache here: the control-plane database role intentionally has
    # no direct write access to plataforma.idempotency_keys.
    activation = provision_tenant(conn, auth, tenant_id)
    storefront = _ensure_storefront(conn, company_id, name, country, currency, domain, key, locale) if domain else None
    return {'customer_ref': reference, 'tenant_id': str(tenant_id), 'company_id': str(company_id),
            'installation_id': str(installation['id']), 'status': 'READY_SHARED',
            'activation': activation, 'storefront': storefront}


def _ensure_storefront(conn, company_id, company_name, country, currency, domain, key, locale=None):
    nodes = conn.execute("SELECT operaciones.nodos_leer(%s,NULL,NULL,100) value", (company_id,)).fetchone()['value']
    node = next((item for item in nodes if item['code'] == 'MAIN'), None)
    if not node:
        conn.execute("SELECT set_config('app.current_operation','operations.nodes.create',true)")
        node = conn.execute("SELECT operaciones.nodo_crear(%s,%s::jsonb,%s) value", (
            company_id, json.dumps({'code': 'MAIN', 'name': company_name + ' Principal',
                                    'branch_type': 'STORE', 'country_code': country,
                                    'location': {}, 'accepts_orders': True}), key + ':node')).fetchone()['value']
    if not node['accepts_orders']:
        conn.execute("SELECT set_config('app.current_operation','operations.nodes.configure',true)")
        node = conn.execute("SELECT operaciones.nodo_configurar(%s,%s,%s::jsonb) value", (
            company_id, node['id'], json.dumps({'version': node['version'],
                                                'accepts_orders': True}))).fetchone()['value']
    if node['status'] == 'DRAFT':
        conn.execute("SELECT set_config('app.current_operation','operations.nodes.transition',true)")
        node = conn.execute("SELECT operaciones.nodo_transicionar(%s,%s,%s,'ACTIVE',%s) value", (
            company_id, node['id'], node['version'], 'Activación inicial del alta')).fetchone()['value']
    conn.execute("SELECT set_config('app.current_operation','digital_sales.ecommerce.configure',true)")
    stores = conn.execute("SELECT ventas_digitales.tiendas_leer(%s,NULL,100) value", (company_id,)).fetchone()['value']
    store = next((item for item in stores if item['domain'] == domain), None)
    if not store:
        configuration = {'currency': currency}
        if locale:
            configuration['localization'] = {'baseLocale': locale, 'enabledLocales': [locale]}
        store = conn.execute("SELECT ventas_digitales.tienda_configurar(%s,NULL,%s,%s,%s,NULL,%s::jsonb) value", (
            company_id, node['id'], domain, company_name,
            json.dumps({'configuration': configuration, 'modules': []}))).fetchone()['value']
    if store['status'] != 'ACTIVE':
        store = conn.execute("SELECT ventas_digitales.tienda_configurar(%s,%s,NULL,NULL,NULL,%s,%s::jsonb) value", (
            company_id, store['id'], store['version'], json.dumps({'status': 'ACTIVE'}))).fetchone()['value']
    return {'node_id': str(node['id']), 'node_status': node['status'],
            'store_id': str(store['id']), 'store_status': store['status'], 'domain': store['domain']}
