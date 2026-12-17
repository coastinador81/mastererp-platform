"""Compose domain commands into one optimistic transaction, never partial commits."""
from copy import deepcopy
from uuid import uuid4
from .store import Mutation, StorageConflict


class AtomicBuffer:
    def __init__(self, storage):
        self.storage, self.scope = storage, storage.scope
        self.changes = {}

    @staticmethod
    def identity(table, key):
        return table, tuple(sorted(key.items()))

    def get(self, table, key):
        change = self.changes.get(self.identity(table, key))
        return deepcopy(change.after) if change is not None else self.storage.get(table, key)

    def query(self, table):
        rows = self.storage.query(table)
        for change in self.changes.values():
            if change.table != table:
                continue
            rows = [row for row in rows if not all(row.get(name) == value for name, value in change.key.items())]
            if change.after is not None:
                rows.append(deepcopy(change.after))
        return rows

    def transact(self, mutations, request_token):
        changes = list(mutations)
        identities = [self.identity(m.table, m.key) for m in changes]
        if len(set(identities)) != len(identities):
            raise ValueError('Duplicate command transaction target')
        for change in changes:
            if self.get(change.table, change.key) != change.before:
                raise StorageConflict('Buffered command observed a conflicting state')
        for identity, change in zip(identities, changes):
            original = self.changes.get(identity)
            self.changes[identity] = Mutation(change.table, deepcopy(change.key),
                deepcopy(original.before if original is not None else change.before), deepcopy(change.after))

    def commit(self):
        if self.changes:
            self.storage.transact(list(self.changes.values()), uuid4().hex)
