from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from tenant_security.http import HttpError
from tenant_onboarding.services.owner_access import assign_owner


class Result:
    def __init__(self, row): self.row = row
    def fetchone(self): return self.row


ISSUER = "https://issuer.example/pool"


def payload(email='owner@example.com'):
    return {'email': email, 'confirmed_identity': {
        'email': email.strip().lower(), 'issuer': ISSUER, 'subject': 'subject'}}


def test_assign_owner_requires_confirmed_identity_registration(monkeypatch):
    monkeypatch.setenv('COGNITO_ISSUER', ISSUER)
    conn = MagicMock()
    conn.execute.side_effect = [Result(None), Result({'user_id': None})]
    with pytest.raises(HttpError) as failure:
        assign_owner(conn, str(uuid4()), payload())
    assert failure.value.code == 'owner_identity_not_registered'


def test_assign_owner_returns_active_verified_user(monkeypatch):
    monkeypatch.setenv('COGNITO_ISSUER', ISSUER)
    tenant, user = uuid4(), uuid4()
    conn = MagicMock()
    conn.execute.side_effect = [Result(None), Result({'user_id': user})]
    result = assign_owner(conn, str(tenant), payload('Owner@Example.com '))
    assert result == {'tenant_id': str(tenant), 'owner_user_id': str(user), 'status': 'ACTIVE'}
    assert conn.execute.call_args_list[1].args[1][1] == 'owner@example.com'
    assert conn.execute.call_args_list[1].args[1][2:] == (ISSUER, 'subject')


def test_assign_owner_rejects_unverified_or_mismatched_identity(monkeypatch):
    monkeypatch.setenv('COGNITO_ISSUER', ISSUER)
    with pytest.raises(HttpError) as missing:
        assign_owner(MagicMock(), str(uuid4()), {'email': 'owner@example.com'})
    assert missing.value.code == 'identity_not_configured'
    value = payload(); value['confirmed_identity']['email'] = 'other@example.com'
    with pytest.raises(HttpError) as mismatch:
        assign_owner(MagicMock(), str(uuid4()), value)
    assert mismatch.value.code == 'owner_identity_mismatch'
