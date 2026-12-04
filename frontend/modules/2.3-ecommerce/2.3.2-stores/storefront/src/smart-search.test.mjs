import assert from 'node:assert/strict';
import test from 'node:test';
import { matchesSmartSearch } from './smart-search.ts';

const product = (name, description = '', category_ref = '') => ({ id: name, name, description, category_ref, price: 1, available: 1 });
const categories = [{ slug: 'pasapalos', name: 'Pasapalos y snacks' }];

test('antojos encuentra productos relacionados aunque la palabra no aparezca', () => {
  assert.equal(matchesSmartSearch(product('Chocolate con leche'), 'antojos', categories), true);
  assert.equal(matchesSmartSearch(product('Papas crujientes'), 'antojos', categories), true);
  assert.equal(matchesSmartSearch(product('Detergente líquido'), 'antojos', categories), false);
});

test('la búsqueda considera la categoría real del backend', () => {
  assert.equal(matchesSmartSearch(product('Mix familiar', '', 'pasapalos'), 'snacks', categories), true);
});
