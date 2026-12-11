import test from 'node:test';
import assert from 'node:assert/strict';
import { workspaceSections, workspaceHref } from './navigation.mjs';
import { ecommerceWorkspacePath, ecommerceWorkspaceDestination } from './workspace-entry.mjs';

test('all former sections open their canonical workspace', () => {
  for (const route of Object.keys(workspaceSections)) {
    assert.equal(ecommerceWorkspacePath('#/' + route), workspaceHref(route));
  }
});

test('preserves supported details and catalog creation including old catalog aliases', () => {
  assert.equal(ecommerceWorkspacePath('#/orders/order-1/view'), '/espacio/ecommerce/pedidos/order-1');
  assert.equal(ecommerceWorkspacePath('#/inventory/product-1/view'), '/espacio/ecommerce/inventario/product-1');
  assert.equal(ecommerceWorkspacePath('#/nodes/node-1/view'), '/espacio/ecommerce/nodos/node-1');
  assert.equal(ecommerceWorkspacePath('#/products/new'), '/espacio/ecommerce/catalogo/productos/nuevo/alta');
  assert.equal(ecommerceWorkspacePath('#/modulos/catalogo/categorias/bebidas/view'), '/espacio/ecommerce/catalogo/categorias/bebidas');
});

test('destination is fixed and excludes OAuth, tenant parameters and malformed paths', () => {
  for (const hash of ['', '#//evil.example', '#/constructor', '#/unknown', '#/orders/%2f%2fevil/view', '#/orders/%E0%A4/view']) {
    const destination = new URL(ecommerceWorkspaceDestination(hash));
    assert.equal(destination.origin, 'https://ai-dev.uonify.com');
    assert.equal(destination.search, '');
    assert.equal(destination.hash, '');
  }
  assert.equal(ecommerceWorkspaceDestination('#/orders/order-1/view?token=private&tenant=other'),
    'https://ai-dev.uonify.com/espacio/ecommerce/pedidos/order-1');
  assert.equal(ecommerceWorkspacePath('#/orders/one/extra/path'), '/espacio/ecommerce/pedidos');
});
