import {test} from 'node:test';
import assert from 'node:assert/strict';
import {selectedSupplierNodes,supplierVisitDays} from './supplierNodes.mjs';
const a='00000000-0000-0000-0000-000000000001',b='00000000-0000-0000-0000-000000000002';
test('at least one actual node identifier required',()=>{for(const ids of [[],null,undefined,['invalid']])assert.throws(()=>selectedSupplierNodes(ids));assert.deepEqual(selectedSupplierNodes([a]),[a]);});
test('multiple nodes normalized without modifying input',()=>{const ids=[b,a];assert.deepEqual(selectedSupplierNodes(ids),[a,b]);assert.deepEqual(ids,[b,a]);});
test('duplicates rejected rather than silently dropped',()=>assert.throws(()=>selectedSupplierNodes([a,a])));
test('selection bound enforced',()=>assert.throws(()=>selectedSupplierNodes(Array(101).fill(a))));

test('each node retains a different visit day',()=>assert.deepEqual(supplierVisitDays([a,b],{[a]:'1',[b]:'4'}),{[a]:1,[b]:4}));
test('day missing or out of range rejected',()=>{for(const days of [{},{[a]:0},{[a]:8},{[a]:true}])assert.throws(()=>supplierVisitDays([a],days));});
test('removed nodes do not enter the payload',()=>assert.deepEqual(supplierVisitDays([a],{[a]:'2',[b]:'5'}),{[a]:2}));
