import test from 'node:test';
import assert from 'node:assert/strict';
import { shoppingAisles } from './shopping-aisles.mjs';
const categories=[{slug:'harinas',name:'Harinas'},{slug:'arroz',name:'Arroz'},{slug:'pasta',name:'Pastas'},{slug:'leche',name:'Leche'},{slug:'jabon',name:'Jabones'},{slug:'mascotas',name:'Mascotas'}];
const products=categories.map(category=>({id:category.slug,name:category.name,category_ref:category.slug,price:1,available:2}));
const catalog={store:{},categories,products};
test('crea tres pasillos de varias categorías, no un pasillo por categoría',()=>{
 const aisles=shoppingAisles(catalog);
 assert.deepEqual(aisles.map(item=>item.id),['despensa','desayuno','limpieza']);
 assert.deepEqual(aisles[0].sections.map(section=>section.slug),['harinas','arroz','pasta']);
 assert.equal(aisles[0].products.length,3);
});
test('no cambia las categorías ni los productos del catálogo',()=>{
 const original=JSON.stringify(catalog);shoppingAisles(catalog);assert.equal(JSON.stringify(catalog),original);
});
test('sin productos no inventa destacados ni productos de categoría',()=>{
 assert.ok(shoppingAisles({...catalog,products:[]}).every(item=>!item.sections.length&&!item.products.length));
});
test('las categorías coincidentes se asignan una sola vez',()=>{
 const data={...catalog,categories:[{slug:'crema',name:'Crema de Arroz'}],products:[{...products[0],id:'crema',category_ref:'crema'}]};
 assert.equal(shoppingAisles(data).flatMap(item=>item.sections).length,1);
});
