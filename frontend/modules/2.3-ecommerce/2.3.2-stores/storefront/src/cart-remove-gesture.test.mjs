import test from 'node:test';
import assert from 'node:assert/strict';
import {shouldRemoveCartLine as remove} from './cart-remove-gesture.mjs';
test('solo un arrastre izquierdo deliberado elimina',()=>{
 assert.equal(remove(-100,8,-.2,320),true);
 assert.equal(remove(-40,4,-.8,320),true);
 for(const [x,y,v] of [[100,0,1],[-20,0,-.1],[-100,120,-1],[0,100,0]]) assert.equal(remove(x,y,v,320),false);
});
