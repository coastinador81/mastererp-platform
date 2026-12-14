import assert from 'node:assert/strict';
import test from 'node:test';
import {hasSeenTour, markTourSeen, tourStorageKey} from './guidedHelpState.mjs';

test('tour progress is isolated by tenant, company, tour and version', () => {
  const values = new Map();
  const storage = {localStorage:{getItem:key=>values.get(key)??null,setItem:(key,value)=>values.set(key,value)}};
  const current={scope:'tenant-a.company-a',tourKey:'transport-delivery-methods',version:3};
  assert.equal(tourStorageKey(current),'mastererp.tour.tenant-a.company-a.transport-delivery-methods.v3');
  assert.equal(hasSeenTour(storage,current),false);
  markTourSeen(storage,current);
  assert.equal(hasSeenTour(storage,current),true);
  assert.equal(hasSeenTour(storage,{...current,scope:'tenant-a.company-b'}),false);
  assert.equal(hasSeenTour(storage,{...current,version:4}),false);
});

test('a dismissed tour stays dismissed across sessions in the same browser', () => {
  const values = new Map();
  const session = () => ({
    localStorage: {getItem: key => values.get(key), setItem: (key, value) => values.set(key, value)},
  });
  const tour = {scope:'issuer.operator-a.tenant.company.ecommerce',tourKey:'order-detail',version:1};
  markTourSeen(session(), tour);
  assert.equal(hasSeenTour(session(), tour), true);
  assert.equal(hasSeenTour(session(), {...tour,scope:'issuer.operator-b.tenant.company.ecommerce'}), false);
  assert.equal(hasSeenTour(session(), {...tour,tourKey:'store-delivery'}), false);
});

test('a blocked storage getter disables auto-open without breaking manual close', () => {
  const host = {get localStorage(){throw new Error('Storage blocked');}};
  const tour = {scope:'operator-a',tourKey:'products',version:1};
  assert.equal(hasSeenTour(host,tour), true);
  assert.doesNotThrow(() => markTourSeen(host,tour));
});
