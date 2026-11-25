import assert from 'node:assert/strict';
import test from 'node:test';
import { checkoutPresentationVariant, presentationOptions, uniqueProductPresentations } from './presentation-groups.ts';

const product = (id, price) => ({id, price, attributes: {_catalog: {
  presentation_group: {key:'atun-natural', name:'Atún Natural', label:id + ' g'},
  variants: [{key:'base', label:id + ' g'}],
}}});
const small = product('140', 2.32);
const large = product('170', 2.75);
const other = {id:'other'};

test('a family appears once in listings and retains the real products as options', () => {
  assert.deepEqual(uniqueProductPresentations([small, large, other]), [small, other]);
  assert.deepEqual(presentationOptions([small, large, other], large), [small, large]);
  assert.equal(checkoutPresentationVariant(large)?.label, '170 g');
  assert.equal(large.price, 2.75);
});
