import test from 'node:test';import assert from 'node:assert/strict';import{buildPricingRule}from'./deliveryPricing.mjs';
test('builds the canonical pricing payload',()=>{assert.deepEqual(buildPricingRule({pricing_kind:'MIXED',currency:'USD',base_fee:1,percentage:3,included_km:5,per_extra_km:.5,maximum_km:15,free_from:50}),{kind:'MIXED',currency:'USD',base_fee:1,percentage:3,included_km:5,per_extra_km:.5,maximum_km:15,free_from:50});});
test('free pricing has no irrelevant values',()=>{assert.deepEqual(buildPricingRule({pricing_kind:'FREE',currency:'USD',base_fee:99}),{kind:'FREE',currency:'USD'});});
test('preserves the company EUR currency',()=>{assert.deepEqual(buildPricingRule({pricing_kind:'FIXED',currency:'EUR',base_fee:4}),{kind:'FIXED',currency:'EUR',base_fee:4});});
test('never invents USD when company currency is unavailable',()=>{assert.deepEqual(buildPricingRule({pricing_kind:'FIXED',currency:'',base_fee:4}),{kind:'FIXED',currency:'',base_fee:4});});
