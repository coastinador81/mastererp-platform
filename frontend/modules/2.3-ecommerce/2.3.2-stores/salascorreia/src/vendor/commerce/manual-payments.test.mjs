import test from 'node:test';
import assert from 'node:assert/strict';
import {manualMethod, manualReferenceValid, manualFieldsValid} from './manual-payments.mjs';

test('legacy numeric references and new textual references remain distinct', () => {
  assert.equal(manualReferenceValid({}, 'ABC-1234'), false);
  assert.equal(manualReferenceValid({}, '001234'), true);
  assert.equal(manualReferenceValid({referenceFormat:'text'}, 'ABC-1234'), true);
  assert.equal(manualReferenceValid({referenceFormat:'text'}, 'abc\n123'), false);
  assert.equal(manualReferenceValid({referenceFormat:'text'}, 'a'.repeat(41)), false);
});
test('only configured fields are accepted and international telephone declarations are bounded', () => {
  const method={fields:[{id:'phone',type:'tel',required:true}]};
  assert.equal(manualFieldsValid(method,{}),false);
  assert.equal(manualFieldsValid(method,{phone:'+351912345678'}),true);
  assert.equal(manualFieldsValid(method,{phone:'04121234567'}),false);
  assert.equal(manualFieldsValid(method,{phone:'+351912345678',paid:'true'}),false);
  assert.equal(manualFieldsValid({fields:[{id:'note',type:'text',required:false}]},{note:'a'.repeat(121)}),false);
  assert.equal(manualMethod({paymentDetails:{customMethods:[{id:'mbway',enabled:false}]}},'custom:mbway'),undefined);
});
