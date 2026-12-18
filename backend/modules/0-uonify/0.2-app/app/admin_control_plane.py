"""Uonify admin facade for customer installations; credentials never reach the browser."""
import re
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Request
from pydantic import Field

from .admin_security import require_admin, require_capability, audit
from .mastererp_control import ControlPlaneUnavailable, installation_path, request as control_request
from .onboarding import StrictBody
from .security import require_origin
from .admin_installation_plans import build_plan_payload


class AssessmentBody(StrictBody):
    installationId: str
    companyId: str
    monthlyOrders: int = Field(ge=0, le=100_000_000)
    catalogSkus: int = Field(ge=0, le=100_000_000)
    stores: int = Field(ge=1, le=100_000)
    nodes: int = Field(ge=1, le=100_000)
    requiresFinance: bool
    relationalReporting: bool


class DecisionBody(StrictBody):
    decision: str
    reason: str = Field(min_length=3, max_length=1000)
    version: int = Field(ge=1)


class CreatePlanBody(StrictBody):
    installationId: str = Field(pattern=r'^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$')
    assessmentId: str = Field(pattern=r'^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$')
    planVersion: int = Field(ge=1)
    resourceSetRef: str = Field(pattern=r'^[a-z0-9][a-z0-9._-]{2,99}$')
    isolation: Literal['POOLED', 'DEDICATED']


class ManagedAdoptionBody(StrictBody):
    installationId: str = Field(pattern=r'^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$')
    action: Literal['ATTEST', 'PREPARE', 'COMPLETE']
    payload: dict


def _binding(connection, customer_id):
    row = connection.execute("""SELECT customer_id,tenant_id,company_id FROM admin_customer_control_bindings
        WHERE customer_id=%s AND status='active'""", (customer_id,)).fetchone()
    if not row:
        raise HTTPException(404, detail={'error': 'control_binding_not_found',
                                         'message': 'El cliente todavía no está vinculado con MasterERP.'})
    return row


def _remote(method, path, binding, admin, payload=None):
    try:
        status, data = control_request(method, path, tenant_id=str(binding['tenant_id']),
                                       admin_id=str(admin['id']), payload=payload)
    except ControlPlaneUnavailable:
        raise HTTPException(503, detail={'error': 'control_plane_unavailable',
                                         'message': 'El control de instalaciones no está disponible.'}) from None
    if status >= 400:
        code = data.get('code', 'control_plane_error') if isinstance(data, dict) else 'control_plane_error'
        message = data.get('error', 'No se pudo completar la operación.') if isinstance(data, dict) else 'No se pudo completar la operación.'
        raise HTTPException(status if status in (400, 403, 404, 409) else 503,
                            detail={'error': code, 'message': message})
    return data


def _profile(answers):
    relational = (answers.relationalReporting or answers.requiresFinance
                  or answers.monthlyOrders > 50_000 or answers.catalogSkus > 100_000
                  or answers.stores > 10 or answers.nodes > 25)
    return 'SCALE_RELATIONAL' if relational else 'STANDARD_SERVERLESS'


def _is_current_plan(plan, plans):
    """Regla ÚNICA de vigencia, compartida por la proyección (status) y la decisión (409), sin fiarse
    del orden en que MasterERP devuelva los planes: un plan es el vigente de su instalación si su
    plan_version es el máximo."""
    return plan['plan_version'] == max(p['plan_version'] for p in plans)


def _projected_plan_status(plan, plans):
    """Status que ve la consola: un plan a la espera que YA NO es el vigente de su instalación se
    proyecta 'SUPERSEDED', así la consola deja de ofrecerlo como pendiente. Misma regla que la
    decisión, así que la consola nunca ofrece un plan que la fachada rechazaría con 409 plan_superseded."""
    if plan['status'] == 'AWAITING_APPROVAL' and not _is_current_plan(plan, plans):
        return 'SUPERSEDED'
    return plan['status']


def _locate_plan(connection, binding, admin, customer_id, plan_id):
    """Busca el plan PERSISTIDO por su id entre las instalaciones del cliente (así se valida que le
    pertenece: si no aparece, 404). Devuelve (plan_remoto, es_vigente) o None; «es vigente» por
    _is_current_plan, la misma regla que usa la proyección."""
    rows = connection.execute("""SELECT installation_id FROM admin_customer_installations
        WHERE customer_id=%s ORDER BY created_at""", (customer_id,)).fetchall()
    for local in rows:
        remote = _remote('GET', installation_path(str(local['installation_id'])), binding, admin)
        plans = remote.get('plans', [])
        for plan in plans:
            if str(plan['id']) == plan_id:
                return plan, _is_current_plan(plan, plans)
    return None


def _stored_plan_hash(plan):
    """Verificación server-side de la huella PERSISTIDA antes de llamar a MasterERP: si falta o, tras
    strip, no son exactamente 64 hex en minúscula, se corta (falla cerrado). La huella nunca viene del
    navegador, así que una inválida aquí es un problema de integridad del servidor, no del cliente → 503."""
    digest = (plan.get('manifest_sha256') or '').strip()
    if not re.fullmatch(r'[0-9a-f]{64}', digest):
        raise HTTPException(503, detail={'error': 'plan_hash_invalid',
                                         'message': 'La huella almacenada del plan no es válida.'})
    return digest


def _plan_decision_detail(decision, plan_id, plan_version):
    """Detalle de auditoría de la decisión: dice QUÉ plan se decidió, SIN la huella. La huella queda en
    MasterERP (deployment_plan_approvals, con el actor); nuestra bitácora la lee la consola, así que ahí no va."""
    return decision + ' · plan ' + plan_id + ' · versión ' + str(plan_version)


def _plan_decision_payload(plan, is_current, decision, reason, version):
    """Lo que se manda a MasterERP: la huella sale del plan PERSISTIDO, nunca del navegador. `version`
    es la versión OPTIMISTA que la consola ve como `optimisticVersion` (p['version']). Comprueba, EN
    ESTE ORDEN: (1) versión optimista distinta → 409 plan_version_conflict; (2) el plan ya no está a la
    espera → 409 plan_already_decided (si no, repetir la decisión de un plan ya decidido que no es el
    vigente devolvería la instalación a PLANNING con una huella vieja por la rama idempotente de
    MasterERP, deployments.py:284-287); (3) sigue AWAITING pero no es el vigente de su instalación →
    409 plan_superseded; (4) huella persistida inválida → 503. La rama idempotente de MasterERP solo
    queda para dos peticiones simultáneas (las serializa el FOR UPDATE)."""
    if version != plan['version']:
        raise HTTPException(409, detail={'error': 'plan_version_conflict',
                                         'message': 'La versión del plan ya no es la vigente.'})
    if plan['status'] != 'AWAITING_APPROVAL':
        raise HTTPException(409, detail={'error': 'plan_already_decided',
                                         'message': 'El plan ya está decidido.'})
    if not is_current:
        raise HTTPException(409, detail={'error': 'plan_superseded',
                                         'message': 'Existe una versión más reciente del plan.'})
    return {'decision': decision, 'reason': reason, 'plan_sha256': _stored_plan_hash(plan)}


def routes(settings, database):
    router = APIRouter(prefix='/api/admin/customers')

    @router.get('/{customer_id}/control-plane')
    def get_control(customer_id: str, incoming: Request):
        with database.connect() as connection:
            admin = require_admin(connection, incoming)
            require_capability(admin, 'customers.provisioningReview')
            binding = _binding(connection, customer_id)
            modules = connection.execute("""SELECT module_code,module_name,contract_version,status,required
                FROM admin_customer_modules WHERE customer_id=%s ORDER BY required DESC,module_name""",
                (customer_id,)).fetchall()
            installations = connection.execute("""SELECT installation_id,nexus_connection_ref,account_label,
                region,connection_status,checked_at FROM admin_customer_installations
                WHERE customer_id=%s ORDER BY created_at""", (customer_id,)).fetchall()
            values = []
            for local in installations:
                remote = _remote('GET', installation_path(str(local['installation_id'])), binding, admin)
                values.append(_project_installation(remote, local))
            return {'customerId': customer_id, 'tenantId': str(binding['tenant_id']),
                    'companyId': str(binding['company_id']),
                    'modules': [{'code': row['module_code'], 'name': row['module_name'],
                                 'version': row['contract_version'], 'status': row['status'],
                                 'required': row['required']} for row in modules], 'installations': values}

    @router.post('/{customer_id}/control-plane/assessments')
    def assess(customer_id: str, body: AssessmentBody, incoming: Request):
        require_origin(incoming, settings.origin)
        with database.connect() as connection:
            admin = require_admin(connection, incoming)
            require_capability(admin, 'customers.provisioningReview')
            binding = _binding(connection, customer_id)
            if str(binding['company_id']) != body.companyId:
                raise HTTPException(403, detail={'error': 'company_mismatch', 'message': 'La empresa no pertenece al cliente.'})
            answers = body.model_dump(exclude={'installationId', 'companyId'})
            payload = {'assessment_id': str(uuid4()), 'company_id': body.companyId,
                       'answers': answers, 'recommended_profile': _profile(body)}
            result = _remote('POST', installation_path(body.installationId, '/assessments'), binding, admin, payload)
            audit(connection, admin, 'customer.provisioning.assessment', target_type='cliente',
                  target_id=customer_id, target_label=customer_id, detail='Evaluación creada')
            return {'assessment': _assessment(result['assessment'], answers)}

    @router.post('/{customer_id}/control-plane/assessments/{assessment_id}/decision')
    def decide_assessment(customer_id: str, assessment_id: str, body: DecisionBody, incoming: Request):
        require_origin(incoming, settings.origin)
        if body.decision not in ('APPROVED', 'REJECTED'):
            raise HTTPException(400, detail={'error': 'invalid_decision', 'message': 'Decisión inválida.'})
        with database.connect() as connection:
            admin = require_admin(connection, incoming); require_capability(admin, 'customers.provisioningApprove')
            binding = _binding(connection, customer_id)
            result = _remote('POST', '/v1/assessments/' + str(UUID(assessment_id)) + '/decision', binding, admin,
                             body.model_dump())
            audit(connection, admin, 'customer.provisioning.assessment_decision', target_type='cliente',
                  target_id=customer_id, target_label=customer_id, reason=body.reason, detail=body.decision)
            return {'assessment': _assessment(result['assessment'], None)}

    @router.post('/{customer_id}/control-plane/plans')
    def create_plan(customer_id: str, body: CreatePlanBody, incoming: Request):
        require_origin(incoming, settings.origin)
        with database.connect() as connection:
            admin = require_admin(connection, incoming)
            require_capability(admin, 'customers.provisioningReview')
            binding = _binding(connection, customer_id)
            installation_id = str(body.installationId)
            owned = connection.execute('''SELECT installation_id FROM admin_customer_installations
                WHERE customer_id=%s AND installation_id=%s''',
                (customer_id, UUID(body.installationId))).fetchone()
            if not owned:
                raise HTTPException(404, detail={'error': 'installation_not_found'})
            remote = _remote('GET', installation_path(installation_id), binding, admin)
            modules = connection.execute('''SELECT module_code,contract_version
                FROM admin_customer_modules WHERE customer_id=%s AND status='CONTRACTED'
                ORDER BY module_code''', (customer_id,)).fetchall()
            payload = build_plan_payload(remote, binding['company_id'], body, modules)
            result = _remote('POST', installation_path(installation_id, '/plans'), binding, admin, payload)
            plan = result['plan']
            audit(connection, admin, 'customer.provisioning.plan_created', target_type='cliente',
                  target_id=customer_id, target_label=customer_id,
                  detail='Plan creado pendiente de aprobación')
            return {'plan': {'id': str(plan['id']), 'version': plan['plan_version'],
                             'optimisticVersion': plan['version'], 'status': plan['status']},
                    'idempotent': result.get('idempotent', False)}

    @router.post('/{customer_id}/control-plane/plans/{plan_id}/decision')
    def decide_plan(customer_id: str, plan_id: str, body: DecisionBody, incoming: Request):
        require_origin(incoming, settings.origin)
        if body.decision not in ('APPROVED', 'REJECTED'):
            raise HTTPException(400, detail={'error': 'invalid_decision', 'message': 'Decisión inválida.'})
        with database.connect() as connection:
            admin = require_admin(connection, incoming); require_capability(admin, 'customers.provisioningApprove')
            binding = _binding(connection, customer_id)
            canonical = str(UUID(plan_id))
            located = _locate_plan(connection, binding, admin, customer_id, canonical)
            if not located:
                raise HTTPException(404, detail={'error': 'plan_not_found',
                                                 'message': 'El plan no pertenece a este cliente.'})
            plan, is_current = located
            payload = _plan_decision_payload(plan, is_current, body.decision, body.reason, body.version)
            _remote('POST', '/v1/deployment-plans/' + canonical + '/decision', binding, admin, payload)
            audit(connection, admin, 'customer.provisioning.plan_decision', target_type='cliente',
                  target_id=customer_id, target_label=customer_id, reason=body.reason,
                  detail=_plan_decision_detail(body.decision, canonical, plan['plan_version']))
            return {'ok': True}

    @router.post('/{customer_id}/control-plane/managed-adoption')
    def managed_adoption(customer_id: str, body: ManagedAdoptionBody, incoming: Request):
        require_origin(incoming, settings.origin)
        with database.connect() as connection:
            admin = require_admin(connection, incoming)
            require_capability(admin, 'customers.provisioningApprove')
            binding = _binding(connection, customer_id)
            installation = UUID(body.installationId)
            owned = connection.execute('''SELECT installation_id FROM admin_customer_installations
                WHERE customer_id=%s AND installation_id=%s''', (customer_id, installation)).fetchone()
            if not owned:
                raise HTTPException(404, detail={'error': 'installation_not_found'})
            if 'action' in body.payload:
                raise HTTPException(400, detail={'error': 'invalid_request'})
            payload = dict(body.payload)
            if body.action == 'ATTEST':
                receipt = payload.get('receipt')
                if not isinstance(receipt, dict) or {'plan_sha256', 'tenant_id', 'installation_id'} & receipt.keys():
                    raise HTTPException(400, detail={'error': 'server_owned_adoption_scope'})
                remote = _remote('GET', installation_path(str(installation)), binding, admin)
                plan = next((p for p in remote.get('plans', []) if str(p['id']) == payload.get('plan_id')), None)
                if plan is None:
                    raise HTTPException(404, detail={'error': 'plan_not_found'})
                payload['receipt'] = {**receipt, 'tenant_id': str(binding['tenant_id']),
                    'installation_id': str(installation), 'plan_sha256': _stored_plan_hash(plan)}
            result = _remote('POST', installation_path(str(installation), '/managed-adoption'),
                binding, admin, {'action': body.action, **payload})
            audit(connection, admin, 'customer.provisioning.managed_adoption', target_type='cliente',
                target_id=customer_id, target_label=customer_id, detail=body.action)
            if 'deployment_run' in result:
                run = result['deployment_run']
                return {'deploymentRun': {name: str(run[name]) if name in ('id', 'plan_id') else run[name]
                    for name in ('id', 'plan_id', 'operation_mode', 'status', 'attempt')},
                    'idempotent': result.get('idempotent', False)}
            return result

    return router


def _assessment(row, answers):
    return {'id': str(row['id']), 'companyId': str(row['company_id']),
            'recommendedProfile': row.get('recommended_profile'), 'status': row['status'],
            'version': row['version'], 'answers': answers or row.get('answers') or {}}


def _project_installation(remote, local):
    item = remote['installation']; assessments = remote.get('assessments', [])
    plans = remote.get('plans', []); runs = remote.get('deployment_runs', [])
    # Only server-verified status is projected; provider credentials never cross this facade.
    readiness = remote.get('readiness') or {'ready': False}
    latest = _assessment(assessments[0], None) if assessments else None
    return {'id': str(item['id']), 'reference': item['installation_ref'], 'environment': item['environment'],
            'region': item['region'], 'status': item['status'], 'version': item['version'],
            'profile': plans[0].get('profile') if plans else None, 'assessment': latest,
            'connection': {'reference': local['nexus_connection_ref'], 'accountLabel': local['account_label'],
                           'region': local['region'], 'status': local['connection_status'],
                           'checkedAt': local['checked_at'].isoformat() if local['checked_at'] else None},
            'activationReadiness': readiness,
            'managedAdoption': remote.get('managed_adoption'),
            'sourceConnections': [{'type': c['connection_type'], 'status': c['status'],
                                   'owner': c.get('github_owner'), 'region': c.get('aws_region')}
                                  for c in remote.get('connections', [])],
            'repositories': [{'type': r['repository_type'], 'owner': r['github_owner'],
                              'name': r['repository_name'], 'status': r['status']}
                             for r in remote.get('repositories', [])],
            'validationEvidence': [{'type': e['evidence_type'], 'status': e['status']}
                                   for e in remote.get('validation_evidence', [])],
            'plans': [{'id': str(p['id']), 'version': p['plan_version'], 'profile': p.get('profile'),
                       'status': _projected_plan_status(p, plans), 'optimisticVersion': p['version'],
                       'createdAt': p['created_at']} for p in plans],
            'runs': [{'id': str(r['id']), 'planId': str(r['plan_id']), 'attempt': r['attempt'],
                      'operationMode': r['operation_mode'], 'status': r['status'],
                      'createdAt': r['created_at'],
                      'finishedAt': r['finished_at'] if r['finished_at'] else None,
                      'errorCode': r['error_code']} for r in runs]}
