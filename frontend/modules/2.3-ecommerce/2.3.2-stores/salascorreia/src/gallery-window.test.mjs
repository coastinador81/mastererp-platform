import assert from 'node:assert/strict';
import test from 'node:test';
import { galleryImageWindow } from './gallery-window.mjs';
test('opening a long gallery does not load every secondary photo',()=>{
  assert.deepEqual(galleryImageWindow(20,0),[0,1]);
  assert.deepEqual(galleryImageWindow(20,10),[9,10,11]);
  assert.deepEqual(galleryImageWindow(20,19),[18,19]);
});
test('single or missing images do not create navigation pages',()=>{
  assert.deepEqual(galleryImageWindow(1,0),[0]);
  assert.deepEqual(galleryImageWindow(0,0),[]);
});
test('a stale selection after changing variant stays within actual photos',()=>{
  assert.deepEqual(galleryImageWindow(3,20),[1,2]);
  assert.deepEqual(galleryImageWindow(3,-1),[0,1]);
});
