import test from 'node:test';
import assert from 'node:assert/strict';
import {shouldOpenPurchasesPreview,stripDemoFromPurchasesUrl} from './purchasesEntry.mjs';
const open=extra=>shouldOpenPurchasesPreview({dev:true,...extra});
test('Compras and ?vista=solicitudes-compra never open the demo, even with demo=compras',()=>{
 for(const extra of [{view:'solicitudes-compra'},{view:'solicitudes-compra',demo:'compras'},{view:'solicitudes-compra',demo:'compras',datos:'reales'}])assert.equal(open(extra),false);
});
test('Resumen and Sugerencias stay on the demo in DEV, and require demo=compras when there is no vista',()=>{
 assert.equal(open({view:'resumen-compras'}),true);
 assert.equal(open({view:'sugerencias-compras'}),true);
 assert.equal(open({demo:'compras'}),true);
 assert.equal(open({}),false);
 assert.equal(open({view:'resumen-compras',datos:'reales'}),false);
 assert.equal(open({view:'resumen-compras',dev:false}),false);
});
test('strips leftover demo flags from a Compras URL so the real screen stays selected',()=>{
 assert.equal(stripDemoFromPurchasesUrl('/?demo=compras&vista=solicitudes-compra&compra_demo=DEMO-COM-001'),'/?vista=solicitudes-compra');
 assert.equal(stripDemoFromPurchasesUrl('/?vista=solicitudes-compra'),null);
 assert.equal(stripDemoFromPurchasesUrl('/?demo=compras&vista=resumen-compras'),null);
});
