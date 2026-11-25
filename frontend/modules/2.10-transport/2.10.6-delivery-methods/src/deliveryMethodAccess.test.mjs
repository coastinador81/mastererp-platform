import assert from 'node:assert/strict';
import test from 'node:test';
import {canManageDeliveryMethods} from './deliveryMethodAccess.mjs';

test('allows delivery method mutations only with the canonical write capability', () => {
  assert.equal(canManageDeliveryMethods(['transport.delivery_methods.read']), false);
  assert.equal(canManageDeliveryMethods(['transport.delivery_methods.write']), true);
  assert.equal(canManageDeliveryMethods(), false);
});
