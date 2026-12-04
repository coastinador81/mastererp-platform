"""Alta asistida de clientes sin crear identidades ficticias ni infraestructura."""
import json
import re
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from .admin_security import audit, require_admin, require_capability
from .installation_profile import evaluate_installation
from .mastererp_control import ControlPlaneUnavailable, request as control_request
from .security import require_origin


PROFILES = ('STANDARD_SERVERLESS', 'SCALE_RELATIONAL')
MODULES = {
    'digital_sales.ecommerce', 'erp.catalog', 'erp.inventory', 'erp.operations',
    'erp.finance', 'erp.transport', 'crm', 'marketing', 'productivity', 'pos',
    'services', 'agent_center', 'studio',
}
EMAIL = re.compile(r'^[^\s@]+@[^\s@]+\.[^\s@]+$')
DOMAIN = re.compile(
    r'^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?'
    r'(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+$')


class StrictBody(BaseModel):
    model_config = ConfigDict(extra='forbid')


class AssessmentBody(StrictBody):
    monthlyOrders: int = Field(ge=0, le=100_000_000)
    skuCount: int = Field(ge=0, le=100_000_000)
    storeCount: int = Field(ge=1, le=100_000)
    nodeCount: int = Field(ge=1, le=100_000)
    integrationCount: int = Field(ge=0, le=10_000)
    concurrentUsers: int = Field(ge=1, le=1_000_000)
    annualGrowthPercent: int = Field(ge=0, le=10_000)
    requiresDedicatedIsolation: bool = False
    requiresAdvancedReporting: bool = False
    policyVersion: str | None = None
    recommendedIsolation: str | None = None
    reviewRequired: bool = False


class AssistedCustomerBody(StrictBody):
    companyName: str = Field(min_length=2, max_length=150)
    ownerName: str = Field(min_length=2, max_length=150)
    ownerEmail: str = Field(min_length=3, max_length=254)
    accessOwnerEmail: str = Field(min_length=3, max_length=254)
    storefrontDomain: str | None = Field(default=None, min_length=4, max_length=253)
    countryCode: str = Field(min_length=2, max_length=2)
    baseCurrencyCode: str = Field(min_length=3, max_length=3)
    timezone: str = Field(min_length=1, max_length=60)
    locale: str = Field(pattern=r'^[a-z]{2}-[A-Z]{2}$')
    modules: list[str] = Field(min_length=1, max_length=20)
    assessment: AssessmentBody


class AssessmentEvaluationBody(StrictBody):
    modules: list[str] = Field(min_length=1, max_length=20)
    assessment: AssessmentBody


class RetryAssistedBody(StrictBody):
    storefrontDomain: str | None = Field(default=None, min_length=4, max_length=253)


class UpdateAssistedModulesBody(StrictBody):
    modules: list[str] = Field(min_length=1, max_length=20)


class UpdateOwnerAccessBody(StrictBody):
    email: str = Field(min_length=3, max_length=254)


def recommend_profile(modules, assessment):
    evaluation = evaluate_installation(modules, assessment)
    return evaluation.profile, list(evaluation.reasons + evaluation.blockers)


def _public(row):
    domain = row['storefront_domain']
    dns_status = row.get('dns_status') or 'PENDING'
    return {
        'id': str(row['id']), 'customerRef': row['customer_ref'],
        'companyName': row['company_name'], 'ownerName': row['owner_name'],
        'ownerEmail': row['owner_email'], 'countryCode': row['country_code'],
        'accessOwnerEmail': row.get('access_owner_email') or '',
        'accessOwnerStatus': row.get('access_owner_status') or 'NOT_CONFIGURED',
        'accessOwnerUserId': str(row['access_owner_user_id']) if row.get('access_owner_user_id') else None,
        'storefrontDomain': domain, 'dnsStatus': dns_status,
        'adminUrl': 'https://ecom-dev.uonify.com/' if row.get('tenant_id') else None,
        'storefrontUrl': f'https://{domain}/' if domain and dns_status == 'ACTIVE' else None,
        'baseCurrencyCode': row['base_currency_code'], 'timezone': row['timezone'],
        'locale': row['locale'],
        'modules': row['modules'], 'assessment': row['assessment'],
        'recommendedProfile': row['recommended_profile'],
        'recommendationReasons': row['recommendation_reasons'],
        'status': row['status'], 'version': row['version'],
        'tenantId': str(row['tenant_id']) if row['tenant_id'] else None,
        'companyId': str(row['company_id']) if row['company_id'] else None,
        'installationId': str(row['installation_id']) if row['installation_id'] else None,
        'provisioningError': row['provisioning_error'],
        'createdAt': row['created_at'].isoformat(),
    }


def _provision(row, admin_id):
    payload = {
        'customer_ref': row['customer_ref'], 'company_name': row['company_name'],
        'country_code': row['country_code'], 'base_currency_code': row['base_currency_code'],
        'timezone': row['timezone'], 'locale': row['locale'], 'modules': row['modules'],
        'storefront_domain': row['storefront_domain'],
        'recommended_profile': row['recommended_profile'],
        'idempotency_key': 'customer:' + str(row['id']),
    }
    try:
        return control_request('POST', '/v1/tenants', admin_id=str(admin_id), payload=payload)
    except ControlPlaneUnavailable:
        return 503, {'code': 'control_plane_unavailable'}


def _record_provisioning(database, identifier, admin, modules, status, remote):
    ready = status == 201 and isinstance(remote, dict) and all(
        remote.get(key) for key in ('tenant_id', 'company_id', 'installation_id'))
    with database.connect() as connection:
        if ready:
            row = connection.execute('''UPDATE admin_customer_intakes SET status='READY',tenant_id=%s,
                company_id=%s,installation_id=%s,provisioning_error=NULL,version=version+1,updated_at=now()
                WHERE id=%s RETURNING *''', (remote['tenant_id'], remote['company_id'],
                remote['installation_id'], identifier)).fetchone()
            connection.execute('''INSERT INTO admin_customer_control_bindings
                (customer_id,tenant_id,company_id,created_by) VALUES(%s,%s,%s,%s)
                ON CONFLICT(customer_id) DO NOTHING''', (row['customer_ref'], remote['tenant_id'],
                remote['company_id'], admin['id']))
            connection.execute('''INSERT INTO admin_customer_installations
                (customer_id,installation_id,region) VALUES(%s,%s,'us-west-1')
                ON CONFLICT(customer_id,installation_id) DO NOTHING''',
                (row['customer_ref'], remote['installation_id']))
            for module in modules:
                connection.execute('''INSERT INTO admin_customer_modules
                    (customer_id,module_code,module_name,status,required) VALUES(%s,%s,%s,'CONTRACTED',%s)
                    ON CONFLICT(customer_id,module_code) DO NOTHING''',
                    (row['customer_ref'], module, module, module == 'digital_sales.ecommerce'))
        else:
            code = remote.get('code', 'customer_provisioning_failed') if isinstance(remote, dict) else 'customer_provisioning_failed'
            row = connection.execute('''UPDATE admin_customer_intakes SET status='ACTION_REQUIRED',
                provisioning_error=%s,version=version+1,updated_at=now() WHERE id=%s RETURNING *''',
                (code, identifier)).fetchone()
    return row


def _storefront_ready(domain, tenant_id, admin_id):
    try:
        status, response = control_request(
            'GET', f'/v1/storefront-domains/{domain}/verify', admin_id=str(admin_id),
            tenant_id=str(tenant_id))
        return status == 200 and response.get('active') is True
    except (ControlPlaneUnavailable, ValueError, AttributeError):
        return False


def _reconcile_storefront_domains(database, rows, admin_id):
    """Promote verified domains once; bound probes and never downgrade on transient failures."""
    candidates = [row for row in rows if row.get('tenant_id') and row.get('storefront_domain')
                  and row.get('dns_status') != 'ACTIVE'][:3]
    verified = [row['id'] for row in candidates if _storefront_ready(
        row['storefront_domain'], row['tenant_id'], admin_id)]
    if not verified:
        return rows
    with database.connect() as connection:
        connection.execute('''UPDATE admin_customer_intakes SET dns_status='ACTIVE',
            version=version+1,updated_at=now() WHERE id=ANY(%s::uuid[]) AND dns_status<>'ACTIVE' ''',
            (verified,))
        refreshed = connection.execute(
            '''SELECT * FROM admin_customer_intakes WHERE status <> 'CANCELLED'
               ORDER BY created_at DESC LIMIT 100''').fetchall()
    return refreshed


def routes(settings, database):
    router = APIRouter(prefix='/api/admin/customers')

    @router.get('/assisted')
    def list_assisted(request: Request):
        with database.connect() as connection:
            admin = require_admin(connection, request)
            rows = connection.execute(
                '''SELECT * FROM admin_customer_intakes
                   WHERE status <> 'CANCELLED' ORDER BY created_at DESC LIMIT 100''').fetchall()
        rows = _reconcile_storefront_domains(database, rows, admin['id'])
        return {'intakes': [_public(row) for row in rows]}

    @router.post('/assisted/evaluation')
    def evaluate_assisted(body: AssessmentEvaluationBody, request: Request):
        require_origin(request, settings.origin)
        modules = list(dict.fromkeys(body.modules))
        invalid = set(modules) - MODULES
        if not modules or invalid:
            raise HTTPException(400, detail={'error': 'invalid_modules',
                                             'message': 'Selecciona módulos válidos.'})
        with database.connect() as connection:
            admin = require_admin(connection, request)
            require_capability(admin, 'customers.create')
        return {'evaluation': evaluate_installation(modules, body.assessment).public()}

    @router.post('/assisted', status_code=201)
    def create_assisted(body: AssistedCustomerBody, request: Request):
        require_origin(request, settings.origin)
        email = body.ownerEmail.strip().lower()
        access_owner_email = body.accessOwnerEmail.strip().lower()
        country = body.countryCode.strip().upper()
        currency = body.baseCurrencyCode.strip().upper()
        storefront_domain = (body.storefrontDomain or '').strip().lower() or None
        modules = list(dict.fromkeys(body.modules))
        invalid = set(modules) - MODULES
        if (not EMAIL.fullmatch(email) or not EMAIL.fullmatch(access_owner_email)
                or not re.fullmatch(r'[A-Z]{2}', country)
                or not re.fullmatch(r'[A-Z]{3}', currency)):
            raise HTTPException(400, detail={'error': 'invalid_customer',
                                             'message': 'Revisa el correo y el país.'})
        if storefront_domain and not DOMAIN.fullmatch(storefront_domain):
            raise HTTPException(400, detail={'error': 'invalid_storefront_domain',
                                             'message': 'Escribe solo el dominio, por ejemplo salascorreia.pt.'})
        if 'digital_sales.ecommerce' in modules and not storefront_domain:
            raise HTTPException(400, detail={'error': 'storefront_domain_required',
                                             'message': 'Indica el dominio de la tienda contratada.'})
        if invalid:
            raise HTTPException(400, detail={'error': 'invalid_modules',
                                             'message': 'Hay módulos fuera del catálogo comercial.'})
        evaluation = evaluate_installation(modules, body.assessment)
        profile, reasons = evaluation.profile, list(evaluation.reasons + evaluation.blockers)
        identifier = uuid4()
        customer_ref = 'acc_' + identifier.hex[:20]
        assessment = body.assessment.model_dump()
        assessment.update({
            'policyVersion': evaluation.policy_version,
            'recommendedIsolation': evaluation.isolation,
            'reviewRequired': evaluation.review_required,
        })
        with database.connect() as connection:
            admin = require_admin(connection, request)
            require_capability(admin, 'customers.create')
            existing = connection.execute(
                '''SELECT id FROM admin_customer_intakes WHERE lower(owner_email)=%s
                   AND status IN ('ASSESSMENT_READY','PROVISIONING','ACTION_REQUIRED','READY')''', (email,)).fetchone()
            if existing:
                raise HTTPException(409, detail={'error': 'customer_intake_exists',
                                                 'message': 'Ya existe un alta abierta para este correo.'})
            row = connection.execute(
                '''INSERT INTO admin_customer_intakes
                   (id,customer_ref,company_name,owner_name,owner_email,access_owner_email,country_code,
                    storefront_domain,base_currency_code,timezone,locale,modules,assessment,recommended_profile,
                    recommendation_reasons,created_by)
                   VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s::jsonb,%s::jsonb,%s,%s::jsonb,%s)
                   RETURNING *''',
                (identifier, customer_ref, body.companyName.strip(), body.ownerName.strip(),
                 email, access_owner_email, country, storefront_domain, currency, body.timezone.strip(), body.locale,
                 json.dumps(modules), json.dumps(assessment), profile,
                 json.dumps(reasons), admin['id'])).fetchone()
            audit(connection, admin, 'customer.assisted_create', target_type='cliente',
                  target_id=customer_ref, target_label=body.companyName.strip(),
                  detail=f'{profile}; {len(modules)} módulos')
        if evaluation.review_required:
            with database.connect() as connection:
                row = connection.execute("""UPDATE admin_customer_intakes
                    SET status='ACTION_REQUIRED',provisioning_error='profile_review_required',
                    version=version+1,updated_at=now() WHERE id=%s RETURNING *""",
                    (identifier,)).fetchone()
            return {'intake': _public(row)}
        status, remote = _provision(row, admin['id'])
        row = _record_provisioning(database, identifier, admin, modules, status, remote)
        return {'intake': _public(row)}

    @router.put('/assisted/{identifier}/owner-access')
    def update_owner_access(identifier: str, body: UpdateOwnerAccessBody, request: Request):
        require_origin(request, settings.origin)
        try:
            intake_id = str(UUID(identifier))
        except (ValueError, TypeError, AttributeError):
            raise HTTPException(400, detail={'error': 'invalid_customer',
                                             'message': 'El identificador no es válido.'}) from None
        email = body.email.strip().lower()
        if not EMAIL.fullmatch(email):
            raise HTTPException(400, detail={'error': 'invalid_owner_email',
                                             'message': 'Indica un correo de acceso válido.'})
        with database.connect() as connection:
            admin = require_admin(connection, request)
            require_capability(admin, 'customers.create')
            current = connection.execute(
                'SELECT * FROM admin_customer_intakes WHERE id=%s FOR UPDATE', (intake_id,)).fetchone()
            if not current or not current['tenant_id']:
                raise HTTPException(409, detail={'error': 'customer_not_ready',
                                                 'message': 'El tenant debe estar creado antes de vincular al propietario.'})
        try:
            status, remote = control_request('PUT', f"/v1/tenants/{current['tenant_id']}/owner",
                                             admin_id=str(admin['id']), tenant_id=str(current['tenant_id']),
                                             payload={'email': email})
        except ControlPlaneUnavailable:
            status, remote = 503, {'code': 'control_plane_unavailable'}
        active = status == 200 and isinstance(remote, dict) and remote.get('owner_user_id')
        pending = status == 409 and isinstance(remote, dict) and remote.get('code') == 'owner_identity_not_registered'
        if not active and not pending:
            code = remote.get('code', 'owner_assignment_failed') if isinstance(remote, dict) else 'owner_assignment_failed'
            raise HTTPException(503, detail={'error': code,
                                             'message': 'No se pudo verificar el acceso del propietario.'})
        with database.connect() as connection:
            row = connection.execute('''UPDATE admin_customer_intakes SET access_owner_email=%s,
                access_owner_status=%s,access_owner_user_id=%s,version=version+1,updated_at=now()
                WHERE id=%s RETURNING *''', (email, 'ACTIVE' if active else 'PENDING_FIRST_ACCESS',
                remote.get('owner_user_id') if active else None, intake_id)).fetchone()
            audit(connection, admin, 'customer.owner_access_update', target_type='cliente',
                  target_id=row['customer_ref'], target_label=row['company_name'],
                  detail='ACTIVE' if active else 'PENDING_FIRST_ACCESS')
        return {'intake': _public(row)}

    @router.post('/assisted/{identifier}/storefront-domain/verify')
    def verify_storefront_domain(identifier: str, request: Request):
        require_origin(request, settings.origin)
        try:
            intake_id = str(UUID(identifier))
        except (ValueError, TypeError, AttributeError):
            raise HTTPException(400, detail={'error': 'invalid_customer',
                                             'message': 'El identificador no es válido.'}) from None
        with database.connect() as connection:
            admin = require_admin(connection, request)
            require_capability(admin, 'customers.create')
            current = connection.execute(
                'SELECT * FROM admin_customer_intakes WHERE id=%s', (intake_id,)).fetchone()
        if not current or not current['tenant_id'] or not current['storefront_domain']:
            raise HTTPException(409, detail={'error': 'storefront_not_ready',
                                             'message': 'La tienda todavía no tiene tenant y dominio.'})
        active = _storefront_ready(current['storefront_domain'], current['tenant_id'], admin['id'])
        with database.connect() as connection:
            row = connection.execute('''UPDATE admin_customer_intakes SET dns_status=%s,
                version=version+1,updated_at=now() WHERE id=%s RETURNING *''',
                ('ACTIVE' if active else 'FAILED', intake_id)).fetchone()
            audit(connection, admin, 'customer.storefront_domain_verify', target_type='cliente',
                  target_id=row['customer_ref'], target_label=row['company_name'],
                  detail='ACTIVE' if active else 'FAILED')
        if not active:
            raise HTTPException(409, detail={'error': 'storefront_domain_unverified',
                                             'message': 'El dominio aún no publica la tienda de este tenant.'})
        return {'intake': _public(row)}

    @router.post('/assisted/{identifier}/retry')
    def retry_assisted(identifier: str, body: RetryAssistedBody, request: Request):
        require_origin(request, settings.origin)
        try:
            intake_id = str(UUID(identifier))
        except (ValueError, TypeError, AttributeError):
            raise HTTPException(400, detail={'error': 'invalid_customer',
                                             'message': 'El identificador no es válido.'}) from None
        with database.connect() as connection:
            admin = require_admin(connection, request)
            require_capability(admin, 'customers.create')
            domain = (body.storefrontDomain or '').strip().lower() or None
            if domain and not DOMAIN.fullmatch(domain):
                raise HTTPException(400, detail={'error': 'invalid_storefront_domain',
                                                 'message': 'Escribe solo el dominio, por ejemplo salascorreia.pt.'})
            current = connection.execute(
                'SELECT * FROM admin_customer_intakes WHERE id=%s AND status=\'ACTION_REQUIRED\'',
                (intake_id,)).fetchone()
            if not current:
                raise HTTPException(409, detail={'error': 'customer_retry_unavailable',
                                                 'message': 'Esta alta no admite reintento.'})
            assessment = AssessmentBody.model_validate(current['assessment'])
            evaluation = evaluate_installation(current['modules'], assessment)
            if evaluation.review_required:
                raise HTTPException(409, detail={'error': 'profile_review_required',
                    'message': 'La arquitectura requiere aprobación antes de aprovisionar.'})
            row = connection.execute('''UPDATE admin_customer_intakes SET status='PROVISIONING',
                storefront_domain=COALESCE(%s,storefront_domain),provisioning_error=NULL,
                version=version+1,updated_at=now()
                WHERE id=%s AND status='ACTION_REQUIRED' RETURNING *''', (domain, intake_id)).fetchone()
            if 'digital_sales.ecommerce' in row['modules'] and not row['storefront_domain']:
                raise HTTPException(400, detail={'error': 'storefront_domain_required',
                                                 'message': 'Indica el dominio antes de reintentar.'})
        status, remote = _provision(row, admin['id'])
        row = _record_provisioning(database, intake_id, admin, row['modules'], status, remote)
        return {'intake': _public(row)}

    @router.patch('/assisted/{identifier}/modules')
    def update_assisted_modules(identifier: str, body: UpdateAssistedModulesBody, request: Request):
        require_origin(request, settings.origin)
        try:
            intake_id = str(UUID(identifier))
        except (ValueError, TypeError, AttributeError):
            raise HTTPException(400, detail={'error': 'invalid_customer',
                                             'message': 'El identificador no es válido.'}) from None
        modules = list(dict.fromkeys(body.modules))
        if set(modules) - MODULES:
            raise HTTPException(400, detail={'error': 'invalid_modules',
                                             'message': 'Hay módulos fuera del catálogo comercial.'})
        with database.connect() as connection:
            admin = require_admin(connection, request)
            require_capability(admin, 'customers.create')
            current = connection.execute(
                '''SELECT * FROM admin_customer_intakes WHERE id=%s FOR UPDATE''',
                (intake_id,)).fetchone()
            if not current or current['status'] != 'ACTION_REQUIRED' or current['tenant_id']:
                raise HTTPException(409, detail={'error': 'customer_edit_unavailable',
                                                 'message': 'Solo se puede editar un alta pendiente sin tenant.'})
            assessment = AssessmentBody.model_validate(current['assessment'])
            evaluation = evaluate_installation(modules, assessment)
            profile = evaluation.profile
            reasons = list(evaluation.reasons + evaluation.blockers)
            assessment_value = assessment.model_dump()
            assessment_value.update({'policyVersion': evaluation.policy_version,
                'recommendedIsolation': evaluation.isolation,
                'reviewRequired': evaluation.review_required})
            row = connection.execute(
                '''UPDATE admin_customer_intakes SET modules=%s::jsonb,recommended_profile=%s,
                   recommendation_reasons=%s::jsonb,assessment=%s::jsonb,
                   provisioning_error=%s,version=version+1,updated_at=now()
                   WHERE id=%s RETURNING *''',
                (json.dumps(modules), profile, json.dumps(reasons), json.dumps(assessment_value),
                 'profile_review_required' if evaluation.review_required else None,
                 intake_id)).fetchone()
            audit(connection, admin, 'customer.assisted_modules_update', target_type='cliente',
                  target_id=row['customer_ref'], target_label=row['company_name'],
                  detail=f'{profile}; {len(modules)} módulos')
        return {'intake': _public(row)}

    return router
