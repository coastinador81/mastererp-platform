"""Per-request authorization and atomic audit helpers for administrative adapters.
Permission callback must call the canonical control plane for the bound company.
"""
from datetime import datetime, timezone
from uuid import UUID, uuid4
from .store import Mutation


class AdminContext:
    def __init__(self, storage, actor_id, correlation_id, permission_check):
        self.storage = storage
        self.actor_id = str(UUID(str(actor_id)))
        self.correlation_id = str(UUID(str(correlation_id)))
        if not callable(permission_check): raise ValueError('Canonical permission check required')
        self.permission_check = permission_check

    def require(self, capability, permission, node=None):
        allowed = self.permission_check(self.actor_id, self.storage.scope.tenant_id,
                                        self.storage.scope.company_id, capability, permission, node)
        if allowed is not True:
            raise PermissionError('Operation denied by canonical control plane')

    def audit(self, entity, identifier, operation):
        event = str(uuid4())
        return Mutation('auditoria.events', {'id': event}, None,
                        {'id': event, 'tenant_id': self.storage.scope.tenant_id, 'actor_user_id': self.actor_id,
                         'module_code': '2.3-ecommerce', 'entity_type': entity, 'entity_id': identifier,
                         'action': operation, 'correlation_id': self.correlation_id, 'metadata': {},
                         'created_at': datetime.now(timezone.utc).isoformat()})

    def transact(self, mutations):
        self.storage.transact(mutations, uuid4().hex)
