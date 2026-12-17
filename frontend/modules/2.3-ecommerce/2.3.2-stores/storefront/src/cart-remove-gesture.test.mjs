import test from 'node:test';
import assert from 'node:assert/strict';
import {shouldRemoveCartLine as remove} from './cart-remove-gesture.mjs';
test('solo un arrastre izquierdo deliberado elimina',()=>{
 assert.equal(remove(-100,8,-.2,320),true);
 assert.equal(remove(-40,4,-.8,320),true);
 for(const [x,y,v] of [[100,0,1],[-20,0,-.1],[-100,120,-1],[0,100,0]]) assert.equal(remove(x,y,v,320),false);
});


test('arrastre vertical cambia una unidad sin confundirse con eliminar',async()=>{
 const {cartQuantitySwipe:quantity}=await import('./cart-remove-gesture.mjs');
 assert.equal(quantity(4,-60),1);assert.equal(quantity(4,60),-1);
 for(const [x,y] of [[0,20],[60,45],[-100,10],[50,-50]]) assert.equal(quantity(x,y),0);
 assert.equal(remove(4,-60,0,320),false);assert.equal(remove(4,60,0,320),false);
});
