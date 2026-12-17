import assert from 'node:assert/strict';
import test from 'node:test';
import { writeCheckoutDraft, readCheckoutDraft, clearCheckoutDraft } from './checkout-draft.mjs';
const memory=()=>{const values=new Map();return {setItem:(key,value)=>values.set(key,value),getItem:key=>values.get(key)||null,removeItem:key=>values.delete(key),values};};
test('a login round-trip retains delivery and payment choices, without sensitive or authoritative data',()=>{
 const storage=memory(),scope='tenant:salascorreia.pt';
 writeCheckoutDraft(storage,scope,{node:'node-1',delivery:'pickup-1',payment:'stripe',address:'private',payer:{phone:'private'},total:1.99,token:'secret'},1000);
 assert.deepEqual(readCheckoutDraft(storage,scope,'node-1',2000),{node:'node-1',delivery:'pickup-1',payment:'stripe'});
 const raw=[...storage.values.values()][0];
 for(const field of ['private','total','token','secret','payer'])assert.ok(!raw.includes(field));
});
test('drafts cannot cross storefront, tenant, node or expiration boundaries',()=>{
 const storage=memory();
 writeCheckoutDraft(storage,'tenant-a:store-a',{node:'one',delivery:'delivery',payment:'cash'},1000);
 assert.equal(readCheckoutDraft(storage,'tenant-b:store-a','one',1001),null);
 assert.equal(readCheckoutDraft(storage,'tenant-a:store-b','one',1001),null);
 assert.equal(readCheckoutDraft(storage,'tenant-a:store-a','two',1001),null);
 assert.equal(readCheckoutDraft(storage,'tenant-a:store-a','one',1000+31*60*1000),null);
 assert.equal(readCheckoutDraft(storage,'tenant-a:store-a','one',999),null);
 clearCheckoutDraft(storage,'tenant-a:store-a');
 assert.equal(readCheckoutDraft(storage,'tenant-a:store-a','one',1001),null);
});
test('malformed or unavailable browser storage never prevents checkout',()=>{
 const storage={getItem:()=>'{invalid',setItem:()=>{throw new Error('blocked');},removeItem:()=>{throw new Error('blocked');}};
 assert.equal(readCheckoutDraft(storage,'scope','node'),null);
 assert.doesNotThrow(()=>writeCheckoutDraft(storage,'scope',{}));
 assert.doesNotThrow(()=>clearCheckoutDraft(storage,'scope'));
 assert.equal(readCheckoutDraft(null,'scope','node'),null);
});
