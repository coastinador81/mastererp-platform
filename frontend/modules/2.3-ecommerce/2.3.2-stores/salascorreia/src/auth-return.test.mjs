import assert from 'node:assert/strict';
import test from 'node:test';
import { authReturnPathForLogin, currentAuthReturnPath, safeAuthReturnPath } from './auth-return.mjs';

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

test('orders and a specific order retain their destination through login and callback retry', () => {
  for (const destination of ['/orders', '/order/f104d219-c4ed-401b-8892-8789e70a1e06']) {
    const saved = authReturnPathForLogin({ pathname: destination, search: '', hash: '' }, null);
    assert.equal(saved, destination);
    assert.equal(authReturnPathForLogin({ pathname: '/auth/callback' }, saved), destination);
  }
});
test('a callback retry never restores an external or callback destination', () => {
  assert.equal(authReturnPathForLogin({ pathname: '/auth/callback' }, 'https://example.com'), '/');
  assert.equal(authReturnPathForLogin({ pathname: '/auth/callback' }, '/auth/callback?code=secret'), '/');
});
