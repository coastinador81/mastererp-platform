import assert from 'node:assert/strict';
import test from 'node:test';
import { cartLineAvailability } from './types.ts';

const snapshot = { id: 'p1', name: 'Produto', price: 2, available: 20 };
const line = { product: snapshot, quantity: 5 };
const catalog = product => ({ products: [product] });

test('switching node uses current stock and keeps unavailable cart lines removable', () => {
  assert.equal(cartLineAvailability(catalog({ ...snapshot, available: 2 }), line), 2);
  assert.equal(cartLineAvailability({ products: [] }, line), 0);
  assert.equal(line.quantity, 5);
  assert.equal(line.product.available, 20);
});

test('removed, inactive and variant-only presentations cannot use stale base availability', () => {
  const variants = [{ key: 'pack', available: 3 }, { key: 'old', available: 12, active: false }];
  const current = catalog({ ...snapshot, attributes: { _catalog: { variants } } });
  assert.equal(cartLineAvailability(current, line), 0);
  assert.equal(cartLineAvailability(current, { ...line, variant: { key: 'pack' } }), 3);
  assert.equal(cartLineAvailability(current, { ...line, variant: { key: 'old' } }), 0);
  assert.equal(cartLineAvailability(current, { ...line, variant: { key: 'removed' } }), 0);
});
