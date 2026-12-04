import assert from 'node:assert/strict';
import test from 'node:test';
import { matchesSmartSearch } from './smart-search.ts';

const product = (name, description = '', category_ref = '') => ({ id: name, name, description, category_ref, price: 1, available: 1 });
const categories = [{ slug: 'pasapalos', name: 'Pasapalos y snacks' }];

test('antojos encuentra productos relacionados aunque la palabra no aparezca', () => {
  const discovery = { version: 1, profile: 'GROCERY' };
  assert.equal(matchesSmartSearch(product('Chocolate con leche'), 'antojos', categories, discovery), true);
  assert.equal(matchesSmartSearch(product('Papas crujientes'), 'antojos', categories, discovery), true);
  assert.equal(matchesSmartSearch(product('Detergente líquido'), 'antojos', categories, discovery), false);
});

test('la búsqueda considera la categoría real del backend', () => {
  assert.equal(matchesSmartSearch(product('Mix familiar', '', 'pasapalos'), 'snacks', categories), true);
});

test('los términos sectoriales no se filtran entre tiendas', () => {
  const chocolate = product('Chocolate con leche');
  const oil = product('Lubricante sintético para motor');
  assert.equal(matchesSmartSearch(chocolate, 'antojos', categories, { version: 1, profile: 'AUTOMOTIVE' }), false);
  assert.equal(matchesSmartSearch(oil, 'mantenimiento', categories, { version: 1, profile: 'AUTOMOTIVE' }), true);
  assert.equal(matchesSmartSearch(oil, 'mantenimiento', categories, { version: 1, profile: 'GENERAL' }), false);
});

test('una tienda puede ampliar su vocabulario sin datos mock de productos', () => {
  const discovery = { version: 1, profile: 'CUSTOM', searchAliases: { regalo: ['chocolate'] } };
  assert.equal(matchesSmartSearch(product('Chocolate oscuro'), 'regalo', categories, discovery), true);
});
