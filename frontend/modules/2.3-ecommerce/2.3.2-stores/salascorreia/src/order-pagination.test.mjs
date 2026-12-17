import test from 'node:test';
import assert from 'node:assert/strict';
import { orderPage } from './order-pagination.mjs';
test('orders paginate five at a time without duplicates or mutating the source', () => {
  const items = Array.from({length:12}, (_, id) => ({id}));
  assert.deepEqual([1,2,3].flatMap(page => orderPage(items,page).items), items);
  assert.equal(orderPage(items,2).items.length,5);
  assert.equal(orderPage(items,3).items.length,2);
  assert.equal(items.length,12);
});
test('invalid and stale URL pages are clamped after filtering', () => {
  for (const value of ['bad', '-2', '1.2', undefined]) assert.equal(orderPage([1,2],value).page,1);
  assert.deepEqual(orderPage([],99), {page:1,items:[]});
  assert.deepEqual(orderPage([1,2,3],8), {page:1,items:[1,2,3]});
});
