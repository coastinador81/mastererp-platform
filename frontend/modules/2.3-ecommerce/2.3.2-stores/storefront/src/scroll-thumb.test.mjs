import test from 'node:test';
import assert from 'node:assert/strict';
import {scrollThumbGeometry, draggedScrollTop} from './scroll-thumb.mjs';
test('el indicador recorre todo el borde entre el inicio y el final',()=>{
 const start=scrollThumbGeometry(0,1500,500,100,0,600);
 const middle=scrollThumbGeometry(500,1500,500,100,0,600);
 const end=scrollThumbGeometry(1000,1500,500,100,0,600);
 assert.equal(start.top,104);assert.equal(end.top,104+468);assert.equal(middle.top,(start.top+end.top)/2);
 assert.equal(end.ratio,1);
});
test('arrastrar hasta el final o inicio limita el scroll sin efectos adicionales',()=>{
 assert.equal(draggedScrollTop(0,468,1000,468),1000);
 assert.equal(draggedScrollTop(500,-9999,1000,468),0);
 assert.equal(draggedScrollTop(500,9999,1000,468),1000);
});
test('sin recorrido, o al redimensionar, no divide por cero ni sale del borde',()=>{
 assert.equal(draggedScrollTop(0,30,0,0),0);
 const value=scrollThumbGeometry(-20,300,300,0,0,20);
 assert.equal(value.maximum,0);assert.equal(value.travel,0);assert.equal(value.ratio,0);
 assert.equal(scrollThumbGeometry(1200,1500,500,0,0,500).ratio,1);
});
