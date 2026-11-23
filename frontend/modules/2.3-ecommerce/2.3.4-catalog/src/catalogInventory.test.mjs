import test from 'node:test';
import assert from 'node:assert/strict';
import {aggregateProductStock, loadCompanyProductStock, productStockText} from './catalogInventory.mjs';

test('aggregates physical stock by product across company nodes', () => {
  assert.deepEqual(aggregateProductStock([
    [{product_id: 'p-1', stock: 4}, {product_id: 'p-2', stock: '1.5'}],
    [{product_id: 'p-1', stock: 3}, {product_id: '', stock: 99}],
  ]), {'p-1': 7, 'p-2': 1.5});
});

test('loads nodes and their canonical inventory with tenant context', async () => {
  const calls = [];
  const runtime = {api: 'https://example.test', tenant: 'tenant-a', company: 'company/a', request: async (url, options) => {
    calls.push([url, options]);
    if (url.endsWith('/nodes?limit=100')) return {items: [{id: 'node/1'}, {id: 'node-2'}]};
    return {items: [{product_id: 'p-1', stock: url.includes('node%2F1') ? 2 : 5}]};
  }};
  assert.deepEqual(await loadCompanyProductStock(runtime), {'p-1': 7});
  assert.equal(calls.length, 3);
  assert.ok(calls.every(([, options]) => options.headers['X-Tenant-Id'] === 'tenant-a'));
  assert.match(calls[0][0], /companies\/company%2Fa\/nodes\?limit=100$/);
});

test('stock text distinguishes unavailable inventory from a verified zero', () => {
  assert.equal(productStockText({}, 'p-1', false), '—');
  assert.equal(productStockText({}, 'p-1', true), '0');
  assert.equal(productStockText({'p-1': 2.25}, 'p-1', true), '2,25');
});
