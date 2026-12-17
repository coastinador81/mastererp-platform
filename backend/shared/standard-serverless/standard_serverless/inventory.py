"""Reservation mutation planner. Caller commits with order, idempotency and audit.
No standalone reservation commit: checkout must remain one atomic operation.
"""
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from uuid import UUID
from .store import Mutation, StorageConflict


class ReservationPlanner:
    def __init__(self, storage):
        self.storage = storage

    def key(self, node, product):
        return {'tenant_id': self.storage.scope.tenant_id, 'empresa_id': self.storage.scope.company_id,
                'nodo_id': str(UUID(node)), 'producto_id': str(UUID(product))}

    def reserve(self, node, quantities):
        aggregated = defaultdict(Decimal)
        for product, quantity in quantities:
            if isinstance(quantity, (bool, float)):
                raise ValueError('Exact decimal quantity required')
            try:
                value = Decimal(quantity)
            except (InvalidOperation, TypeError):
                raise ValueError('Invalid quantity') from None
            if not value.is_finite() or value <= 0 or value.as_tuple().exponent < -6:
                raise ValueError('Positive quantity with at most six decimal places required')
            aggregated[str(UUID(product))] += value
        if not aggregated:
            raise ValueError('No inventory lines')
        mutations, lines = [], []
        for product, quantity in sorted(aggregated.items()):
            key = self.key(node, product)
            before = self.storage.get('catalogo.inventarios', key)
            if before is None or not before.get('ventas_habilitadas'):
                raise StorageConflict('Presentation not available at selected node')
            available = before['existencia'] - before['reservado']
            if quantity > available:
                raise StorageConflict('Insufficient available stock')
            after = {**before, 'reservado': before['reservado'] + quantity,
                     'disponible': available - quantity, 'version': before['version'] + 1}
            mutations.append(Mutation('catalogo.inventarios', key, before, after))
            lines.append({'product_id': product, 'quantity': quantity, 'node_id': node})
        return mutations, lines

    def finish(self, node, quantities, *, commit):
        """Release or consume a reservation, atomically with its guarded state change."""
        if type(commit) is not bool:
            raise ValueError('Explicit inventory disposition required')
        seen, mutations = set(), []
        for product, quantity in quantities:
            product = str(UUID(product))
            if product in seen or isinstance(quantity, (bool, float)):
                raise ValueError('Canonical reservation lines required')
            seen.add(product)
            quantity = Decimal(quantity)
            if not quantity.is_finite() or quantity <= 0:
                raise ValueError('Invalid reservation quantity')
            key = self.key(node, product)
            before = self.storage.get('catalogo.inventarios', key)
            if before is None or before['reservado'] < quantity or before['existencia'] < quantity:
                raise StorageConflict('Reservation stock differs')
            reserved = before['reservado'] - quantity
            existence = before['existencia'] - quantity if commit else before['existencia']
            after = {**before, 'reservado': reserved, 'existencia': existence,
                     'disponible': existence - reserved, 'version': before['version'] + 1}
            mutations.append(Mutation('catalogo.inventarios', key, before, after))
        if not mutations:
            raise ValueError('No reservation lines')
        return mutations

    def restock(self, node, quantities):
        """Restore sellable goods with the owning receipt/cancellation transaction."""
        aggregated = defaultdict(Decimal)
        for product, quantity in quantities:
            if isinstance(quantity, (bool, float)):
                raise ValueError('Exact decimal quantity required')
            quantity = Decimal(quantity)
            if not quantity.is_finite() or quantity <= 0 or quantity.as_tuple().exponent < -6:
                raise ValueError('Invalid restock quantity')
            aggregated[str(UUID(product))] += quantity
        mutations = []
        for product, quantity in sorted(aggregated.items()):
            key = self.key(node, product)
            before = self.storage.get('catalogo.inventarios', key)
            if before is None:
                raise StorageConflict('Receiving inventory not initialized')
            existence = before['existencia'] + quantity
            after = {**before, 'existencia': existence, 'disponible': existence - before['reservado'],
                     'version': before['version'] + 1}
            mutations.append(Mutation('catalogo.inventarios', key, before, after))
        return mutations
