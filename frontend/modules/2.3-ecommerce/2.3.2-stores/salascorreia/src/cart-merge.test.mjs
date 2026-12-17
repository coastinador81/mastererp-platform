import assert from 'node:assert/strict';
import test from 'node:test';
import { cartLineKey, mergeCartLines } from './types.ts';

const product = {
  id: 'harina-pan',
  name: 'P.A.N. Harina de Maíz Sin Gluten',
  price: 1.18,
  available: 20,
  attributes: {
    _catalog: {
      variants: [{ key: 'kg-1', label: '1 kg', active: true, available: 20 }],
    },
  },
};

test('catalog variant and assistant add without variant share one cart line key', () => {
  const variant = product.attributes._catalog.variants[0];
  assert.equal(
    cartLineKey({ product, variant }),
    cartLineKey({ product }),
  );
});

test('mergeCartLines sums quantity when variant was omitted on one line', () => {
  const variant = product.attributes._catalog.variants[0];
  const merged = mergeCartLines([
    { product, quantity: 2, variant },
    { product, quantity: 1 },
  ]);
  assert.equal(merged.length, 1);
  assert.equal(merged[0].quantity, 3);
  assert.equal(merged[0].variant?.key, 'kg-1');
});