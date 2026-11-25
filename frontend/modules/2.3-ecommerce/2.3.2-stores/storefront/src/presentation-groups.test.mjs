import assert from 'node:assert/strict';
import test from 'node:test';
import { checkoutPresentationVariant, groupCombinations, presentationOptions, selectGroupValue, uniqueProductPresentations } from './presentation-groups.ts';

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

test('two attributes expose only real options and preserve their product and variant', () => {
  const original = {key:'original', sku:'P500'};
  const variants = [{key:'short', sku:'S500', image_url:'/short.jpg'}, {key:'inactive', active:false, image_url:'/inactive.jpg'}];
  const p500 = {id:'p500', image_url:'/p500.jpg', attributes:{_catalog:{original_presentation:original, variants,
    presentation_group:{combination:{primary:'Forma',secondary:'Peso',options:[
      {value:'Vermicelli',secondary_value:'500 g'},
      {variant_key:'short',value:'Plumitas',secondary_value:'500 g'},
      {variant_key:'inactive',value:'Dedales',secondary_value:'500 g'},
    ]}}}}};
  const p1000 = {id:'p1000', image_url:'/p1000.jpg', attributes:{_catalog:{presentation_group:{combination:{primary:'Forma',secondary:'Peso',options:[
    {value:'Tornillo',secondary_value:'1 kg'},
  ]}}}}};
  const options = groupCombinations([p500,p1000]);
  assert.equal(options.length,3);
  assert.equal(selectGroupValue(options,'Plumitas','1 kg')?.variant?.sku,'S500');
  assert.equal(selectGroupValue(options,'Tornillo','500 g')?.product.id,'p1000');
  assert.equal(selectGroupValue(options,'Vermicelli','500 g')?.variant,undefined);
});
