"""Audited operator attestations for platform-managed Standard installations.

Receipts refer to checks already executed and reviewed, not promises to test.
Recording evidence does not approve a plan, activate runtime, or mutate AWS.
"""
import json
import os
import re
from uuid import UUID

from tenant_security.http import HttpError
from .deployment_execution import prepare_run, complete_adoption


REPOSITORIES = {'PLATFORM': 'mastererp-platform', 'INFRASTRUCTURE': 'mastererp-infrastructure',
                'DATABASE': 'mastererp-database', 'DOCUMENTATION': 'mastererp-documentation'}
EVIDENCE = {'FUNCTIONAL', 'ISOLATION', 'BACKUP_RESTORE', 'ACCESS'}


def validate_receipt(receipt, tenant, installation):
    if not isinstance(receipt, dict) or set(receipt) != {
            'schema_version', 'tenant_id', 'installation_id', 'plan_sha256', 'account_id', 'region',
            'service_ref', 'repositories', 'evidence', 'adoption'}:
        raise HttpError(400, 'Invalid managed adoption receipt', code='invalid_adoption_receipt')
    if (receipt['schema_version'] != 'managed-standard-adoption-v1'
            or receipt['tenant_id'] != str(tenant) or receipt['installation_id'] != str(installation)
            or not re.fullmatch('[0-9a-f]{64}', str(receipt['plan_sha256']))
            or receipt['account_id'] != os.environ.get('MANAGED_SERVICE_ACCOUNT_ID')
            or receipt['region'] != os.environ.get('AWS_REGION')
            or receipt['service_ref'] != os.environ.get('MANAGED_SERVICE_REF')):
        raise HttpError(409, 'Managed receipt differs from the configured platform service', code='adoption_scope_mismatch')
    repositories = receipt['repositories']
    if not isinstance(repositories, list) or len(repositories) != len(REPOSITORIES):
        raise HttpError(400, 'Four shared repository receipts required', code='invalid_adoption_receipt')
    seen = set()
    for repo in repositories:
        if (not isinstance(repo, dict) or set(repo) != {'type', 'owner', 'name', 'commit', 'receipt_ref'}
                or repo['type'] not in REPOSITORIES or repo['type'] in seen
                or repo['name'] != REPOSITORIES[repo['type']]
                or repo['owner'] != os.environ.get('MANAGED_SERVICE_GITHUB_OWNER')
                or not re.fullmatch(r'(?:[0-9a-f]{40}|[0-9a-f]{64})', str(repo['commit']))
                or not isinstance(repo['receipt_ref'], str) or not repo['receipt_ref'].startswith(
                    f"https://github.com/{repo['owner']}/{repo['name']}/")):
            raise HttpError(400, 'Invalid canonical repository receipt', code='invalid_adoption_receipt')
        seen.add(repo['type'])
    evidence = receipt['evidence']
    if not isinstance(evidence, dict) or set(evidence) != EVIDENCE:
        raise HttpError(400, 'Four acceptance receipts required', code='invalid_adoption_receipt')
    for item in evidence.values():
        if (not isinstance(item, dict) or set(item) != {'status', 'sha256', 'receipt_ref'}
                or item['status'] != 'PASSED' or not re.fullmatch('[0-9a-f]{64}', str(item['sha256']))
                or not isinstance(item['receipt_ref'], str) or not 1 <= len(item['receipt_ref']) <= 500):
            raise HttpError(409, 'Acceptance checks have not passed or lack their reviewed receipts', code='adoption_evidence_pending')
    adoption = receipt['adoption']
    if (not isinstance(adoption, dict) or set(adoption) != {'inventory_sha256', 'comparison_sha256'}
            or any(not re.fullmatch('[0-9a-f]{64}', str(value)) for value in adoption.values())):
        raise HttpError(400, 'Reviewed deployment inventory and comparison required', code='invalid_adoption_receipt')
    return receipt


def dispatch(conn, auth, tenant, installation, payload):
    if getattr(auth, 'claims', {}).get('auth_type') != 'AWS_IAM':
        raise HttpError(403, 'IAM control-plane identity required', code='forbidden')
    action = payload.get('action')
    if action == 'ATTEST' and set(payload) == {'action', 'plan_id', 'receipt'}:
        receipt = validate_receipt(payload['receipt'], tenant, installation)
        result = conn.execute('SELECT plataforma.standard_managed_adoption_attest(%s,%s,%s::jsonb) AS value',
            (installation, UUID(str(payload['plan_id'])), json.dumps(receipt))).fetchone()['value']
        from .deployments import _audit
        _audit(conn, auth, tenant, 'customer_installation', installation, 'installation.managed_adoption.attested',
               {'plan_id': str(payload['plan_id']), 'source': 'OPERATOR_ATTESTATION'})
        return {'managed_adoption': result}
    if action == 'PREPARE' and set(payload) == {'action', 'plan_id', 'idempotency_key', 'target'}:
        plan = UUID(str(payload['plan_id']))
        owned = conn.execute('''SELECT id FROM plataforma.deployment_plans WHERE tenant_id=%s
            AND installation_id=%s AND id=%s AND manifest->'resource_sets'->0->>'profile'='STANDARD_SERVERLESS' ''',
            (tenant, installation, plan)).fetchone()
        if not owned:
            raise HttpError(404, 'Standard plan not found', code='plan_not_found')
        adoption = conn.execute('''SELECT receipt FROM plataforma.standard_managed_adoptions
            WHERE tenant_id=%s AND installation_id=%s AND plan_id=%s AND status='ATTESTED' ''',
            (tenant, installation, plan)).fetchone()
        if not adoption:
            raise HttpError(409, 'Reviewed managed service evidence required', code='adoption_evidence_pending')
        receipt, target = adoption['receipt'], payload['target']
        if (not isinstance(target, dict) or target.get('account_id') != receipt['account_id']
                or target.get('region') != receipt['region']
                or target.get('connection_ref') != 'platform-service:' + receipt['service_ref']):
            raise HttpError(409, 'Deployment target differs from the attested service', code='adoption_scope_mismatch')
        return prepare_run(conn, auth, tenant, {**payload, 'operation_mode': 'ADOPT_EXISTING'})
    if action == 'COMPLETE' and set(payload) == {'action', 'run_id'}:
        run = UUID(str(payload['run_id']))
        owned = conn.execute('''SELECT r.id FROM plataforma.deployment_runs r
            JOIN plataforma.deployment_plans p ON p.id=r.plan_id AND p.tenant_id=r.tenant_id
            WHERE r.tenant_id=%s AND p.installation_id=%s AND r.id=%s AND p.manifest->'resource_sets'->0->>'profile'='STANDARD_SERVERLESS' ''',
            (tenant, installation, run)).fetchone()
        if not owned:
            raise HttpError(404, 'Standard adoption run not found', code='deployment_run_not_found')
        adoption = conn.execute('''SELECT a.receipt,r.plan_sha256,r.receipt AS run_receipt FROM plataforma.standard_managed_adoptions a
            JOIN plataforma.deployment_runs r ON r.tenant_id=a.tenant_id AND r.plan_id=a.plan_id
            WHERE a.tenant_id=%s AND a.installation_id=%s AND r.id=%s AND a.status='ATTESTED' ''',
            (tenant, installation, run)).fetchone()
        if not adoption:
            raise HttpError(409, 'Reviewed adoption receipt required', code='adoption_evidence_pending')
        evidence = {**adoption['receipt']['adoption'], 'plan_sha256': adoption['plan_sha256'].strip(),
                    'intent_sha256': adoption['run_receipt'].get('execution_intent', {}).get('intent_sha256')}
        return complete_adoption(conn, auth, tenant, {'run_id': str(run), 'evidence': evidence,
            'decision': {'adoption_ready': True, 'change_set_required': False, 'blockers': [],
                         'next_action': 'RECORD_NO_MUTATION_RECEIPT'}})
    raise HttpError(400, 'Unsupported managed adoption action', code='invalid_request')
