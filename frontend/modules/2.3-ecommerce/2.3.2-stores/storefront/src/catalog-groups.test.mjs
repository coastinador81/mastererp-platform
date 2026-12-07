import assert from 'node:assert/strict';
import test from 'node:test';
import { categorySlugs, populatedRootCategories, productsInCategory } from './catalog-groups.ts';

const catalog = {
  store: {},
  categories: [
    { slug: 'bebidas', name: 'Bebidas' },
    { slug: 'gaseosas', name: 'Gaseosas', parent_slug: 'bebidas' },
    { slug: 'cola', name: 'Cola', parent_slug: 'gaseosas' },
    { slug: 'vacia', name: 'Vacía' },
  ],
  products: [{ id: '1', name: 'Refresco', price: 1, available: 2, category_ref: 'cola' }],
};

test('incluye productos de todos los descendientes de una categoría', () => {
  assert.deepEqual([...categorySlugs(catalog.categories, 'bebidas')], ['bebidas', 'gaseosas', 'cola']);
  assert.deepEqual(productsInCategory(catalog, 'bebidas').map(product => product.id), ['1']);
});

test('no publica categorías raíz sin productos', () => {
  assert.deepEqual(populatedRootCategories(catalog).map(category => category.slug), ['bebidas']);
});
