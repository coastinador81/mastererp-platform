import test from 'node:test';
import assert from 'node:assert/strict';
import { providerReturnUrl } from './providerReturn.mjs';
test('Stripe callback preserves its opaque proof but excludes unrelated credentials', () => {
  const url = new URL(providerReturnUrl({search: `?state=${'a'.repeat(64)}&code=proof&stripe_flow=refresh&access_token=secret`}));
  assert.equal(url.pathname, '/espacio/nexus');
  assert.equal(url.searchParams.get('code'), 'proof');
  assert.equal(url.searchParams.get('stripe_flow'), 'refresh');
  assert.equal(url.searchParams.has('access_token'), false);
});
test('ordinary Cognito callbacks are not mistaken for provider callbacks', () => {
  assert.equal(providerReturnUrl({search: '?state=cognito-base64_state&code=proof'}), null);
});
test('PayPal requires company context and does not trust browser capability flags', () => {
  assert.equal(providerReturnUrl({search: `?paypal_state=${'b'.repeat(64)}`}), null);
  const url = new URL(providerReturnUrl({search: `?paypal_state=${'b'.repeat(64)}&paypal_company=11111111-1111-1111-1111-111111111111&permissionsGranted=true`}));
  assert.equal(url.searchParams.has('permissionsGranted'), false);
  assert.equal(url.searchParams.get('paypal_company'), '11111111-1111-1111-1111-111111111111');
});
