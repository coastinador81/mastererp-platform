import assert from 'node:assert/strict';
import test from 'node:test';
import { currentAuthReturnPath, safeAuthReturnPath } from './auth-return.mjs';

test('accepts internal storefront paths with query and hash', () => {
  assert.equal(safeAuthReturnPath('/checkout?step=delivery#summary'), '/checkout?step=delivery#summary');
  assert.equal(currentAuthReturnPath({ pathname: '/orders', search: '?status=active', hash: '' }), '/orders?status=active');
});

test('rejects external, protocol-relative and callback destinations', () => {
  assert.equal(safeAuthReturnPath('https://example.com'), '/');
  assert.equal(safeAuthReturnPath('//example.com'), '/');
  assert.equal(safeAuthReturnPath('/auth/callback?code=secret'), '/');
  assert.equal(safeAuthReturnPath('/unknown'), '/');
  assert.equal(safeAuthReturnPath(undefined), '/');
});
