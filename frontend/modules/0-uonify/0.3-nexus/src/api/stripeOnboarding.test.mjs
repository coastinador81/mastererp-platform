import test from 'node:test';
import assert from 'node:assert/strict';
import {readStripeReturn} from './stripeOnboarding.js';

test('Cognito callback remains intact for the shared authentication provider', () => {
  const location={search:'?code=cognito-code&state=base64url_state',pathname:'/auth/callback',hash:''};
  let replacements=0;
  assert.equal(readStripeReturn(location,{replaceState:()=>replacements++}),null);
  assert.equal(replacements,0);
});

test('Stripe callback is consumed only for the contracted hexadecimal state', () => {
  const state='a'.repeat(64);
  const location={search:`?code=stripe-code&state=${state}`,pathname:'/auth/callback',hash:''};
  let replacement='';
  assert.deepEqual(readStripeReturn(location,{replaceState:(_state,_title,url)=>{replacement=url;}}),
    {state,authorizationCode:'stripe-code',error:null,flow:'return'});
  assert.equal(replacement,'/auth/callback#/payments');
});

test('Stripe refresh callback is distinguished from a completed return', () => {
  const state='b'.repeat(64);
  const location={search:`?state=${state}&stripe_flow=refresh`,pathname:'/auth/callback',hash:''};
  assert.equal(readStripeReturn(location,{replaceState:()=>{}}).flow,'refresh');
});
