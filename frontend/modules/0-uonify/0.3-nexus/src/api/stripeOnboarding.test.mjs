import test from 'node:test';
import assert from 'node:assert/strict';
import {disconnectStripeConnection, readStripeReturn} from './stripeOnboarding.js';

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

test('Stripe disconnect sends the current version and requires confirmation', async () => {
  let request;
  const workspace={tenant:'tenant-1',company:'company-1',request:async (path,options) => {
    request={path,options};
    return {schema_version:'payment-provider-connection-v1',status:'DISCONNECTED',version:4};
  }};
  const result=await disconnectStripeConnection(workspace,3);
  assert.equal(result.status,'DISCONNECTED');
  assert.equal(request.path,'/v1/companies/company-1/nexus/payment-providers/stripe/connection');
  assert.equal(request.options.method,'DELETE');
  assert.deepEqual(JSON.parse(request.options.body),{version:3});
  assert.equal(request.options.headers['x-tenant-id'],'tenant-1');
  assert.ok(request.options.headers['idempotency-key']);
});
