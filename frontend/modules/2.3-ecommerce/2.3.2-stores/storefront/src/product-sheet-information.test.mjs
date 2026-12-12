import assert from 'node:assert/strict';
import test from 'node:test';
import { collectProductInformation } from './product-sheet-information.mjs';
test('empty product data does not fabricate information or placeholders',()=>{
  assert.deepEqual(collectProductInformation({},undefined,undefined),{details:[],logistics:[],quick:[],nutrition:[],documents:[]});
});
test('explicit allowlist never exposes costs, supplier fields or catalog expiry',()=>{
  const result=collectProductInformation({brand_ref:'Marca',attributes:{sku:'REF-1',barcode:'12345678',cost_price:9,supplier_identification:'private',expiry_date:'2099-01-01',_catalog:{original_presentation:{net_content:'330 ml'}}}},undefined,'Bebidas');
  assert.equal(result.quick.length,3);
  assert.deepEqual(result.details.map(row=>row.key),['reference','barcode']);
  assert.ok(!JSON.stringify(result).includes('2099'));
  assert.ok(!JSON.stringify(result).includes('private'));
});
test('variant identification never falls back to a different presentation barcode',()=>{
  const result=collectProductInformation({attributes:{sku:'BASE',barcode:'BASE-CODE',sale_unit:'unit',packaging_unit:'box',packaging_factor:24}},{sku:'VARIANT',barcode:'VARIANT-CODE',net_content:'500 ml'},'Bebidas');
  assert.equal(result.details.find(row=>row.key==='barcode').value,'VARIANT-CODE');
  assert.ok(!result.logistics.some(row=>row.key==='unitsPerBox'));
  assert.ok(!JSON.stringify(result).includes('BASE'));
  assert.ok(!collectProductInformation({attributes:{barcode:'BASE'}},{},'').details.some(row=>row.key==='barcode'));
});
test('units per box require a published positive integral factor and unit sales',()=>{
  const attributes={sale_unit:'unit',packaging_unit:'box',packaging_factor:24};
  assert.equal(collectProductInformation({attributes}).quick[0].value,'24');
  for(const factor of [null,'24',0,-1,1.5,Infinity]){
    assert.ok(!collectProductInformation({attributes:{...attributes,packaging_factor:factor}}).logistics.some(row=>row.key==='unitsPerBox'));
  }
  assert.ok(!collectProductInformation({attributes:{...attributes,sale_unit:'kg'}}).quick.length);
});

test('optional public facts expose only populated sections and safe document links',()=>{
  const info=collectProductInformation({attributes:{product_information:{itf:'12345678901234', ingredients:'Água', allergens:'Leite', nutrition:'42 kcal / 100 ml',technical_sheet_url:'https://example.com/sheet.pdf'}}});
  assert.equal(info.nutrition.length,3);
  assert.equal(info.documents.length,1);
  assert.equal(info.logistics[0].key,'itf');
  for(const url of ['javascript:alert(1)','data:text/html,bad','http://example.com/a','https://user:pass@example.com/a']){
    assert.equal(collectProductInformation({attributes:{product_information:{technical_sheet_url:url}}}).documents.length,0);
  }
  assert.ok(!collectProductInformation({attributes:{product_information:{itf:'12345678901234'}}},{sku:'OTHER'}).logistics.length);
});

test('brand and category appear once in quick attributes without an empty details accordion',()=>{
  const info=collectProductInformation({brand_ref:'eneryeti',attributes:{}},undefined,'Bebidas');
  assert.deepEqual(info.quick.map(item=>item.key),['brand','category']);
  assert.deepEqual(info.details,[]);
});
