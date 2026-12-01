from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest

from tenant_security.http import HttpError
from tenant_onboarding.services.owner_access import assign_owner


class Result:
    def __init__(self, row): self.row = row
    def fetchone(self): return self.row


def identity():
    return patch("tenant_onboarding.services.owner_access._confirmed_identity",
                 return_value=("https://issuer.example/pool", "subject"))


def test_assign_owner_requires_confirmed_identity_registration():
    conn = MagicMock()
    conn.execute.side_effect = [Result(None), Result({'user_id': None})]
    with identity(), pytest.raises(HttpError) as failure:
        assign_owner(conn, str(uuid4()), {'email': 'owner@example.com'})
    assert failure.value.code == 'owner_identity_not_registered'


def test_assign_owner_returns_active_verified_user():
    tenant, user = uuid4(), uuid4()
    conn = MagicMock()
    conn.execute.side_effect = [Result(None), Result({'user_id': user})]
    with identity():
        result = assign_owner(conn, str(tenant), {'email': 'Owner@Example.com '})
    assert result == {'tenant_id': str(tenant), 'owner_user_id': str(user), 'status': 'ACTIVE'}
    assert conn.execute.call_args_list[1].args[1][1] == 'owner@example.com'
    assert conn.execute.call_args_list[1].args[1][2:] == ('https://issuer.example/pool', 'subject')
