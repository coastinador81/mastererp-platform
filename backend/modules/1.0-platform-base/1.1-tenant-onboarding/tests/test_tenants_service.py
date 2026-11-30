from types import SimpleNamespace
from uuid import uuid4

from tenant_onboarding.services.tenants import create_tenant


class Result:
    def __init__(self, row):
        self.row = row

    def fetchone(self):
        return self.row


class Connection:
    def __init__(self, tenant_id):
        self.tenant_id = tenant_id
        self.calls = []

    def execute(self, statement, parameters):
        self.calls.append((statement, parameters))
        if "create_tenant_with_owner" in statement:
            return Result({"tenant_id": self.tenant_id})
        if "FROM plataforma.tenants" in statement:
            return Result({"id": self.tenant_id, "code": "shop", "slug": "shop",
                           "name": "Shop", "tenant_type": "business", "status": "draft",
                           "settings": {}})
        return Result(None)


def test_create_tenant_binds_rls_context_before_readback():
    tenant_id = uuid4()
    connection = Connection(tenant_id)
    auth = SimpleNamespace(user_id=uuid4(), claims={}, can_create_tenant=lambda: True)

    result = create_tenant(connection, auth, {
        "code": "shop", "slug": "shop", "name": "Shop", "tenant_type": "business",
        "idempotency_key": "customer:test",
    })

    set_context = next(index for index, call in enumerate(connection.calls)
                       if "set_config('app.current_tenant_id'" in call[0])
    readback = next(index for index, call in enumerate(connection.calls)
                    if "FROM plataforma.tenants" in call[0])
    assert set_context < readback
    assert connection.calls[set_context][1] == (str(tenant_id),)
    assert result["tenant"]["id"] == tenant_id
