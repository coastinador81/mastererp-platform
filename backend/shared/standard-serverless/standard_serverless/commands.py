"""Durable command replay for Standard adapters; scope/permission are caller-owned.
The idempotency mutation must be committed with domain changes, never separately.
"""
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
from uuid import UUID
from .store import Mutation, StorageConflict, wire


class Command:
    def __init__(self, storage, actor_id, operation, key, payload, *, key_limit=100):
        self.storage = storage
        self.actor = str(UUID(actor_id))
        if not isinstance(operation, str) or not operation or len(operation) > 80:
            raise ValueError('Explicit operation required')
        if type(key_limit) is not int or not 1 <= key_limit <= 128:
            raise ValueError('Invalid idempotency key contract')
        if not isinstance(key, str) or not 1 <= len(key) <= key_limit:
            raise ValueError('Idempotency key required')
        self.operation, self.key = operation, key
        self.fingerprint = hashlib.sha256(json.dumps(wire(payload), sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()

    def replay(self):
        cached = self.storage.get('plataforma.idempotency_keys', {'idempotency_key': self.key})
        if cached is None: return False, None
        if (cached.get('actor_user_id') != self.actor or cached.get('operation') != self.operation
                or cached.get('request_tenant_id') != self.storage.scope.tenant_id
                or cached.get('fingerprint_format') != 'standard-command-v1' or cached.get('request_fingerprint') != self.fingerprint):
            raise StorageConflict('Command key belongs to another payload, actor or format')
        return True, deepcopy(cached['response_payload'])

    def mutation(self, resource_id, result):
        return Mutation('plataforma.idempotency_keys', {'idempotency_key': self.key}, None,
                        {'idempotency_key': self.key, 'actor_user_id': self.actor, 'operation': self.operation,
                         'request_tenant_id': self.storage.scope.tenant_id, 'request_fingerprint': self.fingerprint,
                         'fingerprint_format': 'standard-command-v1', 'resource_id': resource_id,
                         'response_payload': deepcopy(result), 'response_body': {},
                         'created_at': datetime.now(timezone.utc).isoformat()})
