import test from 'node:test';
import assert from 'node:assert/strict';
import { isDeliveryQuoteCurrent } from './checkout-confirmation.mjs';

test('free pickup remains confirmable with a current zero-fee quote', () => {
  assert.equal(isDeliveryQuoteCurrent('ready', 'pickup:store-A:cart-1', 'pickup:store-A:cart-1', 0), true);
});
test('changing address, delivery, node or cart invalidates a previously completed quote', () => {
  for (const selection of ['new-address', 'new-delivery', 'new-node', 'new-cart']) {
    assert.equal(isDeliveryQuoteCurrent('ready', 'previous-selection', selection, 3.5), false);
  }
});
test('pending, failed or missing quotes cannot enable confirmation', () => {
  for (const status of ['idle', 'loading', 'error']) assert.equal(isDeliveryQuoteCurrent(status, 'same', 'same', 2), false);
  assert.equal(isDeliveryQuoteCurrent('ready', '', '', 2), false);
});
test('unknown or invalid fee is never interpreted as free delivery', () => {
  for (const fee of [null, undefined, NaN, Infinity, -1, '0']) assert.equal(isDeliveryQuoteCurrent('ready', 'same', 'same', fee), false);
});
