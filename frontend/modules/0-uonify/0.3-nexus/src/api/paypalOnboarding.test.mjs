import test from 'node:test';
import assert from 'node:assert/strict';
import {paypalDestination, paypalReturn, paypalRequest} from './paypalOnboarding.js';
test('PayPal redirect rejects credentials, alternate hosts and live environment', () => {
  for (const url of ['https://evil.test/', 'https://user@www.sandbox.paypal.com/', 'https://www.paypal.com/', 'https://www.sandbox.paypal.com/#token']) {
    assert.throws(() => paypalDestination({status:'ACTION_REQUIRED',action:{type:'REDIRECT',url}}));
  }
  assert.equal(paypalDestination({status:'ACTION_REQUIRED',action:{type:'REDIRECT',url:'https://www.sandbox.paypal.com/onboard'}}), 'https://www.sandbox.paypal.com/onboard');
});
test('Return state does not trust merchant query parameters', () => {
  assert.equal(paypalReturn({search:'?merchantIdInPayPal=FAKE&permissionsGranted=true'}), null);
  assert.deepEqual(paypalReturn({search:'?paypal_state='+ 'a'.repeat(64) +'&paypal_company=00000000-0000-4000-8000-000000000001&merchantIdInPayPal=FAKE'}),
    {state:'a'.repeat(64),company:'00000000-0000-4000-8000-000000000001'});
});
test('Request uses current company and tenant', async () => {
  const workspace={company:'company-two',tenant:'tenant-two',request:async(path,options)=>({path,options})};
  const result=await paypalRequest(workspace,'/connection');
  assert.equal(result.path,'/v1/companies/company-two/nexus/payment-providers/paypal/connection');
  assert.equal(result.options.headers['x-tenant-id'],'tenant-two');
});
