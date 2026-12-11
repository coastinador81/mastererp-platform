import assert from 'node:assert/strict';
import test from 'node:test';
import { orderTracking } from './order-tracking.mjs';

test('pickup never includes a delivery route and maps prepared to ready', () => {
  const result = orderTracking('PREPARED', true);
  assert.deepEqual(result.stages, ['PENDING', 'CONFIRMED', 'PREPARING', 'READY', 'DELIVERED']);
  assert.equal(result.index, 3); assert.equal(result.progress, .8);
});
test('delivery includes distribution and has six presentation stages', () => {
  const result = orderTracking('OUT_FOR_DELIVERY', false);
  assert.equal(result.stages.length, 6); assert.equal(result.index, 4);
  assert.equal(orderTracking('DELIVERED', false).progress, 1);
});
test('cancelled, unknown or inconsistent pickup state never pretends completion', () => {
  for (const state of ['CANCELLED', 'UNKNOWN', 'OUT_FOR_DELIVERY']) {
    assert.equal(orderTracking(state, true).progress, null);
  }
  assert.equal(orderTracking('CANCELLED', true).semantic, 'cancelled');
});

test('presentation semantics distinguish preparation, availability and cancellation', () => {
  assert.equal(orderTracking('PREPARING', false).semantic, 'preparing');
  assert.equal(orderTracking('PREPARED', true).semantic, 'positive');
  assert.equal(orderTracking('DELIVERED', true).semantic, 'positive');
  assert.equal(orderTracking('CONFIRMED', false).semantic, 'normal');
  assert.equal(orderTracking('UNRECOGNIZED', false).semantic, 'unknown');
});
