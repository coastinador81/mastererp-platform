import test from 'node:test';
import assert from 'node:assert/strict';
import {isUpwardCartGesture} from './product-cart-gesture.mjs';
test('un desplazamiento corto hacia arriba permite enviar al carrito',()=>{
 assert.equal(isUpwardCartGesture({x:100,y:200},{x:100,y:170}),true);
 assert.equal(isUpwardCartGesture({x:100,y:200},{x:120,y:170}),true);
});
test('toque, movimiento pequeño, horizontal o hacia abajo no agregan',()=>{
 for(const end of [{x:100,y:200},{x:100,y:180},{x:180,y:180},{x:100,y:230}])
  assert.equal(isUpwardCartGesture({x:100,y:200},end),false);
});
