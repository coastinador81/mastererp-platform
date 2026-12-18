import test from 'node:test';
import assert from 'node:assert/strict';
import {resolvePantryHighlight as resolve} from './pantry-highlight.mjs';
const product={id:'fixture',name:'Producto de prueba local',price:2.5,available:4};
const catalog=config=>({store:{configuration:config?{aisleHighlights:{despensa:config}}:{}},products:[product],categories:[]});
test('elige un producto real vendible sin fijar un identificador en producción',()=>{
 const empty={...product,id:'empty',available:0};
 assert.equal(resolve(catalog(),[empty,product]),product);
 assert.equal(resolve(catalog(),[empty]),null);
});
test('respeta selección, estado y fechas sin sustituir una selección inválida',()=>{
 const now=Date.parse('2026-12-18T12:00:00Z');
 const config={productId:product.id,active:true,startsAt:'2026-12-18T00:00:00Z',endsAt:'2026-12-19T00:00:00Z'};
 assert.equal(resolve(catalog(config),[product],now),product);
 for(const patch of [{active:false},{productId:'missing'},{startsAt:'2027-01-01T00:00:00Z'},{endsAt:'2026-01-01T00:00:00Z'},{startsAt:'invalid'}]){
  assert.equal(resolve(catalog({...config,...patch}),[product],now),null);
 }
});
test('usa disponibilidad de presentación y no modifica el catálogo',()=>{
 const p={...product,available:4,attributes:{_catalog:{variants:[{key:'pack',price_delta:1,available:3,active:true}]}}};
 const c=catalog(); const before=JSON.stringify(p);
 assert.equal(resolve(c,[p]),p);assert.equal(JSON.stringify(p),before);
 assert.equal(resolve(c,[{...product,price:NaN}]),null);
});
