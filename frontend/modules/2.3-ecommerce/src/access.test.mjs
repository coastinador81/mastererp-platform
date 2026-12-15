import test from 'node:test';
import assert from 'node:assert/strict';
import {canOpenOperationsRoute} from './access.mjs';

const authorized = {
  modules: ['erp.operations'],
  permissions: ['operations.orders.read'],
};

test('requires the Operations module and route permission together', () => {
  assert.equal(canOpenOperationsRoute(authorized, 'orders'), true);
  assert.equal(canOpenOperationsRoute({...authorized, modules: []}, 'orders'), false);
  assert.equal(canOpenOperationsRoute({...authorized, permissions: []}, 'orders'), false);
});

test('does not grant a different Operations capability', () => {
  assert.equal(canOpenOperationsRoute(authorized, 'nodes'), false);
  assert.equal(canOpenOperationsRoute(authorized, 'unknown'), false);
});

test('requires the Ecommerce read permission for payment configuration', () => {
  const ecommerce = {...authorized, modules: ['digital_sales.ecommerce'], permissions: ['digital_sales.ecommerce.read']};
  assert.equal(canOpenOperationsRoute(ecommerce, 'payments'), true);
  assert.equal(canOpenOperationsRoute(ecommerce, 'delivery'), true);
  assert.equal(canOpenOperationsRoute({...authorized, permissions: []}, 'payments'), false);
});

test('translations use Ecommerce read access and never inherit Operations access', () => {
  const context = {modules: ['digital_sales.ecommerce'], permissions: ['digital_sales.ecommerce.read']};
  assert.equal(canOpenOperationsRoute(context, 'translations'), true);
  assert.equal(canOpenOperationsRoute({...context, permissions: []}, 'translations'), false);
  assert.equal(canOpenOperationsRoute(authorized, 'translations'), false);
});
