import assert from 'node:assert/strict';
import test from 'node:test';
import { isConversationalFollowUpIntent, isExplicitRecipeIntent, isProductCatalogIntent, isPromotionsIntent, matchesSmartSearch, searchCatalogProducts } from './smart-search.ts';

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

test('el asistente entiende busca productos de harina de maíz', () => {
  const harinas = [
    { slug: 'harina-de-maiz', name: 'Harina de Maíz' },
    { slug: 'harinas', name: 'Harinas' },
  ];
  const catalog = [
    product('P.A.N. Harina de Maíz Sin Gluten', '', 'harina-de-maiz'),
    product('Quaker Harina de Avena', '', 'harinas'),
    product('Arroz blanco', '', 'arroz'),
  ];
  const hits = searchCatalogProducts(catalog, harinas, 'Busca productos de Harina de Maíz', { version: 1, profile: 'GROCERY' }, 8);
  assert.ok(hits.some(item => item.name.includes('Harina de Maíz')));
  assert.equal(hits.some(item => item.name.includes('Arroz')), false);
});

test('harina no devuelve aceite de maíz', () => {
  const catalog = [
    product('MAZEITE ACEITE DE MAÍZ PET', '', 'aceites'),
    product('P.A.N. Harina de Maíz 1kg', '', 'harina-de-maiz'),
  ];
  const hits = searchCatalogProducts(catalog, [], 'busca harina de maiz', { version: 1, profile: 'GROCERY' }, 8);
  assert.ok(hits.some(item => item.name.includes('Harina')));
  assert.equal(hits.some(item => item.name.includes('ACEITE')), false);
});

test('harina de trigo no devuelve harina de maíz', () => {
  const catalog = [
    product('P.A.N. Harina de Maíz 1kg', '', 'harina-de-maiz'),
    product('Harina de Trigo Selecta 1kg', '', 'harinas'),
  ];
  const wheat = searchCatalogProducts(catalog, [], 'harina de trigo', { version: 1, profile: 'GROCERY' }, 8);
  assert.ok(wheat.some(item => /trigo/i.test(item.name)));
  assert.equal(wheat.some(item => /maíz|maiz/i.test(item.name) && !/trigo/i.test(item.name)), false);
  const none = searchCatalogProducts([product('P.A.N. Harina de Maíz', '', 'harina-de-maiz')], [], 'harina de trigo', { version: 1, profile: 'GROCERY' }, 8);
  assert.equal(none.length, 0);
});

test('ajustes de porciones y seguimiento van al asistente, no al catálogo', () => {
  assert.equal(isConversationalFollowUpIntent('puedes hacerlo para unas 8 personas'), true);
  assert.equal(isProductCatalogIntent('puedes hacerlo para unas 8 personas'), false);
  assert.equal(isProductCatalogIntent('somos 6'), false);
});

test('preguntas por promociones no se tratan como búsqueda de producto', () => {
  assert.equal(isPromotionsIntent('¿tienen promociones?'), true);
  assert.equal(isPromotionsIntent('hay ofertas hoy'), true);
  assert.equal(isProductCatalogIntent('¿tienen promociones?'), false);
  assert.equal(isProductCatalogIntent('tienen promociones'), false);
});

test('harina y aceite son búsqueda de catálogo, no receta', () => {
  assert.equal(isProductCatalogIntent('harina'), true);
  assert.equal(isProductCatalogIntent('aceite de maíz'), true);
  assert.equal(isProductCatalogIntent('cuánto cuesta la harina'), true);
  assert.equal(isProductCatalogIntent('harina para hacer pan'), true);
  assert.equal(isExplicitRecipeIntent('harina para hacer pan'), false);
  assert.equal(isProductCatalogIntent('dame una receta con harina'), false);
  assert.equal(isExplicitRecipeIntent('dame una receta con harina'), true);
});

test('aceite no devuelve salsa de tomate', () => {
  const catalog = [
    product('Pampero Salsa Base Tomate', '', 'salsas'),
    product('Mazeite Aceite Vegetal', '', 'aceites'),
  ];
  const hits = searchCatalogProducts(catalog, [], 'aceite', { version: 1, profile: 'GROCERY' }, 8);
  assert.ok(hits.some(item => /aceite|mazeite/i.test(item.name)));
  assert.equal(hits.some(item => /salsa/i.test(item.name)), false);
});
