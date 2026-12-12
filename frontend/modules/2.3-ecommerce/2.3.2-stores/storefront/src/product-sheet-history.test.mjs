import assert from 'node:assert/strict';
import test from 'node:test';
import { rememberProductVisit, previousProductVisit } from './product-sheet-history.mjs';
const visit=(id,scrollOffset)=>({id,presentation:'unit',view:{scrollOffset,activeImage:1,quantity:2,descriptionExpanded:true,expandedSections:['details'],recommendationsOffset:60}});
test('suggested products preserve previous view without mutating its snapshot',()=>{
  const original=visit('original',420);
  const first=rememberProductVisit([],original);
  original.view.expandedSections.push('logistics');
  const second=rememberProductVisit(first,visit('suggested',270));
  const back=previousProductVisit(second);
  assert.equal(back.previous.id,'suggested');assert.equal(back.previous.view.scrollOffset,270);
  const initial=previousProductVisit(back.remaining).previous;
  assert.equal(initial.id,'original');assert.equal(initial.view.scrollOffset,420);
  assert.deepEqual(initial.view.expandedSections,['details']);
  assert.equal(initial.view.quantity,2);assert.equal(initial.view.activeImage,1);
  assert.equal(initial.view.recommendationsOffset,60);
  assert.equal(first.length,1);assert.equal(second.length,2);
});
test('empty trail allows dismiss and repeated visits have independent scroll positions',()=>{
  assert.equal(previousProductVisit([]).previous,undefined);
  let trail=rememberProductVisit([],visit('a',100));
  trail=rememberProductVisit(trail,visit('b',200));
  trail=rememberProductVisit(trail,visit('a',300));
  const last=previousProductVisit(trail);
  assert.equal(last.previous.view.scrollOffset,300);
  assert.equal(previousProductVisit(previousProductVisit(last.remaining).remaining).previous.view.scrollOffset,100);
});
