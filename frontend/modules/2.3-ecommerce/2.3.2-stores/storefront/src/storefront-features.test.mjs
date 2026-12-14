import assert from 'node:assert/strict';
import test from 'node:test';
import { storefrontFeatures } from './storefront-features.mjs';
test('Salas shows the central cart and no assistant, without changing other stores',()=>{
  assert.deepEqual(storefrontFeatures('salascorreia.pt'),{assistantEnabled:false,centralAction:'cart'});
  for(const domain of ['tienda-dev.tumandaito.com','tienda-dev.uonify.com','another.example']){
    assert.deepEqual(storefrontFeatures(domain),{assistantEnabled:true,centralAction:'assistant'});
  }
});
