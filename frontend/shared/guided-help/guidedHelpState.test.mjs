import assert from 'node:assert/strict';
import test from 'node:test';
import {hasSeenTour, markTourSeen, tourStorageKey} from './guidedHelpState.mjs';

test('tour progress is isolated by tenant, company, tour and version', () => {
  const values = new Map();
  const storage = {getItem:key=>values.get(key)??null,setItem:(key,value)=>values.set(key,value)};
  const current={scope:'tenant-a.company-a',tourKey:'transport-delivery-methods',version:3};
  assert.equal(tourStorageKey(current),'mastererp.tour.tenant-a.company-a.transport-delivery-methods.v3');
  assert.equal(hasSeenTour(storage,current),false);
  markTourSeen(storage,current);
  assert.equal(hasSeenTour(storage,current),true);
  assert.equal(hasSeenTour(storage,{...current,scope:'tenant-a.company-b'}),false);
  assert.equal(hasSeenTour(storage,{...current,version:4}),false);
});
