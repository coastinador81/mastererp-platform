"""Build installation plans from persisted customer control data."""
from fastapi import HTTPException


def build_plan_payload(remote, company_id, body, modules):
    installation = remote['installation']
    if str(installation['id']) != str(body.installationId):
        raise HTTPException(409, detail={'error': 'installation_mismatch'})
    assessment = next((item for item in remote.get('assessments', [])
                       if str(item['id']) == str(body.assessmentId)), None)
    if (not assessment or str(assessment['company_id']) != str(company_id)
            or assessment['status'] != 'APPROVED'):
        raise HTTPException(409, detail={'error': 'approved_assessment_required'})
    profile = assessment.get('recommended_profile')
    if profile not in ('STANDARD_SERVERLESS', 'SCALE_RELATIONAL'):
        raise HTTPException(409, detail={'error': 'assessment_profile_missing'})
    fields = ('installation_ref', 'environment', 'region', 'foundation_version', 'source_release')
    if any(not installation.get(key) for key in fields):
        raise HTTPException(409, detail={'error': 'installation_contract_incomplete'})
    if not modules or any(type(row['contract_version']) is not int or row['contract_version'] < 1
                          for row in modules):
        raise HTTPException(409, detail={'error': 'contracted_modules_required'})
    entitlements = sorted({f"{row['module_code']}@{row['contract_version']}" for row in modules})
    return {'assessment_id': str(body.assessmentId), 'plan_version': body.planVersion,
            'manifest': {'schema_version': 'mastererp-installation-v1',
                'installation': {'ref': installation['installation_ref'],
                    **{key: installation[key] for key in fields[1:]}},
                'companies': [{'ref': str(company_id), 'resource_set_ref': body.resourceSetRef,
                               'entitlements': entitlements}],
                'resource_sets': [{'ref': body.resourceSetRef, 'profile': profile,
                                  'isolation': body.isolation, 'contract_version': 1}]}}
