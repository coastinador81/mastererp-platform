import test from 'node:test';
import assert from 'node:assert/strict';
import { shoppingAisles } from './shopping-aisles.mjs';
const expected = [
 ['Víveres y Despensa', ['Arroz', 'Harinas', 'Aceites', 'Enlatados']],
 ['Desayunos y Panadería', ['Panes', 'Café', 'Leche', 'Galletas']],
 ['Carnes, Aves y Congelados', ['Pollo', 'Res', 'Cerdo', 'Congelados']],
 ['Charcutería y Lácteos', ['Quesos', 'Embutidos', 'Mantequilla', 'Huevos']],
 ['Frutas y Verduras', ['Verduras', 'Tubérculos', 'Frutas', 'Hortalizas']],
 ['Bebidas y Licores', ['Agua', 'Refrescos', 'Jugos', 'Cervezas']],
 ['Chucherías y Snacks', ['Salados', 'Chocolates', 'Frutos secos', 'Caramelos']],
 ['Limpieza y Mascotas', ['Detergentes', 'Limpieza', 'Papel', 'Mascotas']],
 ['Cuidado Personal y Bebé', ['Aseo', 'Cuidado bucal', 'Cremas', 'Pañales']],
 ['Combos y Ofertas', ['Combos familiares', 'Emprendedores', 'Ofertas', 'Bultos']],
];
const categories = expected.flatMap(([, sections]) => sections).map((name, index) => ({slug: `c-${index}`, name}));
const products = categories.map(category => ({id: category.slug, name: category.name, category_ref: category.slug, price: 1, available: 2}));
const catalog = {store: {}, categories, products};
test('diez pasillos y cuarenta subcategorías en el orden aprobado', () => {
 const aisles = shoppingAisles(catalog);
 assert.deepEqual(aisles.map(item => [item.name, item.sections.map(section => section.name)]), expected);
 assert.equal(new Set(aisles.map(item => item.id)).size, 10);
 assert.equal(new Set(aisles.flatMap(item => item.sections.map(section => section.slug))).size, 40);
});
test('clasifica productos reales sin duplicarlos entre bloques', () => {
 const aisles = shoppingAisles(catalog);
 for (const section of aisles.flatMap(item => item.sections)) {
  assert.equal(section.products.length, 1, section.name);
  assert.equal(section.products[0].name, section.name);
 }
 assert.equal(aisles.flatMap(item => item.products).length, 40);
});
test('conserva IDs anteriores y no modifica el catálogo', () => {
 const before = JSON.stringify(catalog); const aisles = shoppingAisles(catalog);
 assert.equal(JSON.stringify(catalog), before);
 for (const id of ['despensa', 'desayuno', 'limpieza']) assert.ok(aisles.some(item => item.id === id));
});
test('sin productos conserva la estructura sin inventar artículos', () => {
 const aisles = shoppingAisles({...catalog, categories: [], products: []});
 assert.equal(aisles.length, 10);
 assert.equal(aisles.flatMap(item => item.sections).length, 40);
 assert.ok(aisles.every(item => item.products.length === 0));
});
test('categorías compuestas y sus descendientes no duplican productos', () => {
 const data = {...catalog, categories: [{slug:'leche', name:'Leche y quesos'}, {slug:'queso', name:'Quesos', parent_slug:'leche'}], products:[{...products[0], id:'one', category_ref:'queso'}]};
 assert.equal(shoppingAisles(data).flatMap(item => item.sections).flatMap(section => section.products).length, 1);
});
test('dental y corporal pertenecen a cuidado personal, no despensa o limpieza', () => {
 const data = {...catalog, categories:[{slug:'dental', name:'Pasta dental'}, {slug:'corporal', name:'Jabón corporal'}], products:[{...products[0], id:'dental', category_ref:'dental'}, {...products[0], id:'corporal', category_ref:'corporal'}]};
 const aisles = shoppingAisles(data);
 assert.equal(aisles.find(item => item.id === 'despensa').products.length, 0);
 assert.equal(aisles.find(item => item.id === 'limpieza').products.length, 0);
 assert.equal(aisles.find(item => item.id === 'cuidado-personal').products.length, 2);
});
test('categorías sin coincidencia se conservan en el catálogo original', () => {
 const data = {...catalog, categories:[{slug:'other', name:'Sin clasificar'}], products:[{...products[0], category_ref:'other'}]};
 assert.equal(shoppingAisles(data).flatMap(item => item.products).length, 0);
 assert.equal(data.products.length, 1);
});
