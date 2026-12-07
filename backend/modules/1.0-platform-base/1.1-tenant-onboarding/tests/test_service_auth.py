import os
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from tenant_onboarding.service_auth import (validate_iam_request, resolve_global_service_auth,
                                            resolve_service_auth)
from tenant_security.http import HttpError


ROLE = "arn:aws:iam::277352717693:role/uonify/uonify-dev-backend-role"


def event(role="uonify-dev-backend-role", admin=None):
    return {
        "headers": {"x-uonify-admin-id": str(admin or uuid4())},
        "requestContext": {"authorizer": {"iam": {
            "userArn": f"arn:aws:sts::277352717693:assumed-role/{role}/i-test"
        }}},
    }


def test_iam_request_requires_exact_configured_role(monkeypatch):
    monkeypatch.setenv("CONTROL_PLANE_CALLER_ROLE_ARN", ROLE)
    role, admin = validate_iam_request(event())
    assert role == ROLE
    assert admin
    with pytest.raises(HttpError) as denied:
        validate_iam_request(event("another-role"))
    assert denied.value.status == 403


def test_iam_request_rejects_browser_jwt_and_missing_admin(monkeypatch):
    monkeypatch.setenv("CONTROL_PLANE_CALLER_ROLE_ARN", ROLE)
    with pytest.raises(HttpError) as browser:
        validate_iam_request({"headers": {"authorization": "Bearer redacted"}, "requestContext": {}})
    assert browser.value.status == 403
    invalid = event()
    invalid["headers"] = {}
    with pytest.raises(HttpError) as missing:
        validate_iam_request(invalid)
    assert missing.value.status == 400


def test_service_auth_requires_database_tenant_grant():
    tenant, actor, principal, admin = uuid4(), uuid4(), uuid4(), uuid4()
    conn = MagicMock()
    conn.execute.return_value.fetchone.return_value = None
    with pytest.raises(HttpError) as denied:
        resolve_service_auth(conn, ROLE, tenant, admin)
    assert denied.value.status == 403
    conn.execute.return_value.fetchone.return_value = {
        "principal_id": principal, "actor_user_id": actor,
    }
    auth, resolved = resolve_service_auth(conn, ROLE, tenant, admin)
    assert resolved == principal
    assert auth.user_id == actor
    assert auth.claims == {"auth_type": "AWS_IAM", "delegated_admin_id": str(admin)}


def test_global_service_auth_requires_explicit_customer_create_grant():
    actor, principal, admin = uuid4(), uuid4(), uuid4()
    conn = MagicMock()
    conn.execute.return_value.fetchone.return_value = None
    with pytest.raises(HttpError) as denied:
        resolve_global_service_auth(conn, ROLE, admin)
    assert denied.value.status == 403
    conn.execute.return_value.fetchone.return_value = {
        "principal_id": principal, "actor_user_id": actor,
    }
    auth, resolved = resolve_global_service_auth(conn, ROLE, admin)
    assert resolved == principal
    assert auth.user_id == actor
    assert auth.claims == {
        "auth_type": "AWS_IAM", "delegated_admin_id": str(admin),
        "principal_id": str(principal), "control_capability": "customer.create",
    }
