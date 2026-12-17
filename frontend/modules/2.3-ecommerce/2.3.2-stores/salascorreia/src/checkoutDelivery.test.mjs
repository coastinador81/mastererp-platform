import assert from 'node:assert/strict';
import test from 'node:test';
import {addressOptionTitle} from './checkoutDelivery.mjs';

test('address labels never repeat the delivery method name',()=>{
  assert.equal(addressOptionTitle({label:'Casa',default:false}),'Casa');
  assert.equal(addressOptionTitle({label:'Casa',default:true}),'Casa · Principal');
  assert.equal(addressOptionTitle({label:'',default:true}),'Dirección principal');
  assert.equal(addressOptionTitle({}),'Dirección guardada');
});
