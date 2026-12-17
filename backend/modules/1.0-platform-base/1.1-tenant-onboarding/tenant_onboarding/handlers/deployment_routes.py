from uuid import UUID

from tenant_security.http import HttpError, match_route
from tenant_onboarding.services import deployments


def dispatch(conn, auth, tenant_id, method, path, body):
    if not path.startswith(("/v1/installations", "/v1/assessments", "/v1/deployment-plans")):
        return None
    if not tenant_id:
        raise HttpError(400, "Tenant context is required", code="tenant_context_required")
    tenant_uuid = UUID(tenant_id)
    installation = match_route(method, path, "/v1/installations/{id}")
    assessments = match_route(method, path, "/v1/installations/{id}/assessments")
    assessment_decision = match_route(method, path, "/v1/assessments/{id}/decision")
    plans = match_route(method, path, "/v1/installations/{id}/plans")
    plan_decision = match_route(method, path, "/v1/deployment-plans/{id}/decision")
    adoption = match_route(method, path, "/v1/installations/{id}/managed-adoption")
    if adoption and method == 'POST':
        from tenant_onboarding.services.managed_adoption import dispatch as managed
        return managed(conn, auth, tenant_uuid, UUID(adoption['id']), body), 200
    if method == "POST" and path == "/v1/installations":
        return deployments.create_installation(conn, auth, tenant_uuid, body), 201
    if installation and method == "GET":
        return deployments.get_installation(conn, auth, tenant_uuid, UUID(installation["id"])), 200
    if assessments and method == "POST":
        return deployments.create_assessment(conn, auth, tenant_uuid, UUID(assessments["id"]), body), 201
    if assessment_decision and method == "POST":
        return deployments.decide_assessment(conn, auth, tenant_uuid, UUID(assessment_decision["id"]), body), 200
    if plans and method == "POST":
        return deployments.create_plan(conn, auth, tenant_uuid, UUID(plans["id"]), body), 201
    if plan_decision and method == "POST":
        return deployments.decide_plan(conn, auth, tenant_uuid, UUID(plan_decision["id"]), body), 200
    raise HttpError(404, "Deployment route not implemented", code="route_not_found")
