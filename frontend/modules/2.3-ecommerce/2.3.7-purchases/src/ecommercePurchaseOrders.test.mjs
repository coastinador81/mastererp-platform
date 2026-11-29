import test from 'node:test';
import assert from 'node:assert/strict';
import {purchaseOrdersEndpoint,loadCompletedOrders,readPurchaseOrder,savePurchaseOrderState,costBadge,hasCostAlert,matchesCostFilter,costState,costStateClass,costDifference,currencyLabel,buildCostDecisions,applyCostReview,newIdempotencyKey,withOrderState} from './ecommercePurchaseOrders.mjs';
const company='company-a',tenant='tenant-a',endpoint=purchaseOrdersEndpoint('https://ecom-dev.example/');
const row=(id,extra={})=>({id,company_id:company,clase:'orden_compra',fecha:'2026-11-18',proveedor:'Empaques Rio Claro',numero:'OC-'+id,moneda:'USD',total:'10.00',estado:'completada',estado_version:1,...extra});
const options={endpoint,tenant,company,isCurrent:()=>true};
test('builds the Ecommerce purchases endpoint, not the Finance one',()=>{assert.equal(endpoint,'https://ecom-dev.example/v1/ecommerce/purchases/orders');assert.equal(purchaseOrdersEndpoint(''),'/v1/ecommerce/purchases/orders');});
test('lists completed orders without sending an estado filter and with the tenant header',async()=>{let seen;const items=await loadCompletedOrders({...options,request:async(url,init)=>{seen={url:new URL(url),init};return {data:{items:[row('1')],next_cursor:null}};}});assert.equal(seen.url.pathname,'/v1/ecommerce/purchases/orders');assert.equal(seen.url.searchParams.get('company_id'),company);assert.equal(seen.url.searchParams.has('estado'),false);assert.equal(seen.init.headers['X-MasterERP-Tenant-Id'],tenant);assert.equal(items.length,1);});
test('rejects a listed order that is not completed',async()=>{await assert.rejects(loadCompletedOrders({...options,request:async()=>({data:{items:[row('1',{estado:'transito'})],next_cursor:null}})}),/invalid_order_response/);});
test('reads the detail of an order in any state',async()=>{const order=await readPurchaseOrder({...options,id:'o1',request:async url=>{assert.equal(new URL(url).pathname,'/v1/ecommerce/purchases/orders/o1');return {data:row('o1',{estado:'borrador',lineas:[]})};}});assert.equal(order.estado,'borrador');});
test('saves the manual state with PATCH and the optimistic version',async()=>{let seen;const order=await savePurchaseOrderState({...options,id:'o1',estado:'recepcion',version:1,request:async(url,init)=>{seen={url,init};return {data:row('o1',{estado:'recepcion',estado_version:2,lineas:[]})};}});assert.equal(seen.url,endpoint+'/o1/estado');assert.equal(seen.init.method,'PATCH');assert.equal(seen.init.headers['X-MasterERP-Tenant-Id'],tenant);assert.deepEqual(JSON.parse(seen.init.body),{company_id:company,estado:'recepcion',estado_version:1});assert.equal(order.estado_version,2);});
test('omits an invalid version and rejects unknown states before calling the API',async()=>{let body;await savePurchaseOrderState({...options,id:'o1',estado:'transito',version:'1',request:async(url,init)=>{body=JSON.parse(init.body);return {data:row('o1',{estado:'transito'})};}});assert.deepEqual(body,{company_id:company,estado:'transito'});let calls=0;await assert.rejects(savePurchaseOrderState({...options,id:'o1',estado:'cancelada',request:async()=>{calls++;}}),/invalid_order_state/);assert.equal(calls,0);await assert.rejects(savePurchaseOrderState({...options,id:'o1',estado:'enviada',request:async()=>({data:row('o1',{estado:'borrador'})})}),/invalid_order_response/);});
const costLine=(id,extra={})=>({linea_id:id,posicion:1,descripcion:'Item '+id,cantidad:'1',precio_unitario:'5',producto_id:'p-'+id,producto_version:3,producto_codigo:'C-'+id,producto_nombre:'Producto '+id,moneda_orden:'USD',moneda_catalogo:'USD',costo_catalogo:'4',costo_catalogo_en_moneda_orden:'4',diferencia:'1',diferencia_pct:'25.00',conversion:false,estado_costo:'diferente',accionable:true,revision:null,...extra});
test('cost badge shows the pending alert, reviewed and equal states',()=>{
 assert.deepEqual(costBadge(row('1',{cost_review:{pendientes:2,iguales:1,actualizados:0,dejados:0}})),{kind:'alert',text:'2 líneas con diferencia'});
 assert.deepEqual(costBadge(row('1',{cost_review:{pendientes:1}})),{kind:'alert',text:'1 línea con diferencia'});
 assert.equal(costBadge(row('1',{cost_review:{pendientes:0,actualizados:1,dejados:0,iguales:3}})).kind,'reviewed');
 assert.equal(costBadge(row('1',{cost_review:{pendientes:0,iguales:3}})).kind,'ok');
 assert.equal(costBadge(row('1',{cost_review:{pendientes:0,sin_vinculo:2}})).kind,'none');
 assert.equal(costBadge(row('1')).kind,'none');
 assert.equal(hasCostAlert(row('1',{cost_review:{pendientes:'3'}})),false);
});
test('cost filter keeps only orders with alerts',()=>{
 const rows=[row('1',{cost_review:{pendientes:1}}),row('2',{cost_review:{pendientes:0}}),row('3')];
 assert.deepEqual(rows.filter(r=>matchesCostFilter(r,'alert')).map(r=>r.id),['1']);
 assert.equal(rows.filter(r=>matchesCostFilter(r,'')).length,3);
});
test('cost labels, classes and difference arrows',()=>{
 assert.equal(costState('sin_vinculo'),'Sin producto ligado');assert.equal(costStateClass('sin_tasa'),'badge cost-state cost-state-sin-tasa');assert.equal(costStateClass('x'),'badge cost-state cost-state-otro');
 assert.deepEqual(costDifference(costLine('a')),{direction:'up',arrow:'↑',value:1,pct:25});
 assert.equal(costDifference(costLine('a',{diferencia:'-1',diferencia_pct:'-16.67'})).arrow,'↓');
 assert.equal(costDifference(costLine('a',{diferencia:null})),null);
 assert.equal(currencyLabel('VES'),'Bs.');
});
test('bulk decisions include only actionable different lines and update a product once',()=>{
 const lines=[costLine('a'),costLine('b',{producto_id:'p-a'}),costLine('c',{estado_costo:'igual',accionable:false}),costLine('d',{accionable:false}),costLine('e',{estado_costo:'dejado',accionable:false})];
 assert.deepEqual(buildCostDecisions(lines,'actualizar'),{decisions:[{line_id:'a',action:'actualizar',expected_product_version:3}],skipped:['b']});
 assert.deepEqual(buildCostDecisions(lines,'dejar').decisions,[{line_id:'a',action:'dejar'},{line_id:'b',action:'dejar'}]);
 assert.deepEqual(buildCostDecisions(lines,'dejar',['b']).decisions,[{line_id:'b',action:'dejar'}]);
 assert.throws(()=>buildCostDecisions(lines,'borrar'),/invalid_cost_action/);
 assert.throws(()=>buildCostDecisions([costLine('x',{producto_version:'3'})],'actualizar'),/invalid_cost_line/);
});
test('applies cost decisions with POST, the tenant header and an idempotency key',async()=>{
 let seen;const decisions=[{line_id:'a',action:'dejar'}];
 const order=await applyCostReview({...options,id:'o1',decisions,key:'cost-review-k1',request:async(url,init)=>{seen={url,init};return {data:row('o1',{lineas:[],cost_lines:[costLine('a',{estado_costo:'dejado',accionable:false})],cost_review:{pendientes:0},replayed:false})};}});
 assert.equal(seen.url,endpoint+'/o1/cost-review');assert.equal(seen.init.method,'POST');
 assert.equal(seen.init.headers['X-MasterERP-Tenant-Id'],tenant);assert.equal(seen.init.headers['Idempotency-Key'],'cost-review-k1');
 assert.deepEqual(JSON.parse(seen.init.body),{company_id:company,decisions});
 assert.equal(order.cost_lines[0].estado_costo,'dejado');
 assert.match(newIdempotencyKey(),/^cost-review-[A-Za-z0-9-]+$/);
});
test('rejects empty decisions and responses without the comparison',async()=>{
 let calls=0;await assert.rejects(applyCostReview({...options,id:'o1',decisions:[],request:async()=>{calls++;}}),/invalid_cost_decisions/);assert.equal(calls,0);
 await assert.rejects(applyCostReview({...options,id:'o1',decisions:[{line_id:'a',action:'dejar'}],request:async()=>({data:row('o1',{lineas:[]})})}),/invalid_order_response/);
 await assert.rejects(applyCostReview({...options,id:'o1',decisions:[{line_id:'a',action:'dejar'}],request:async()=>({data:row('o2',{cost_lines:[],cost_review:{}})})}),/invalid_order_response/);
});
test('a state change keeps the comparison and disables actions outside Completada',()=>{
 const order=row('o1',{cost_lines:[costLine('a'),costLine('b',{estado_costo:'igual',accionable:false})],cost_review:{pendientes:1},cost_review_accionable:true});
 const moved=withOrderState(order,row('o1',{estado:'recepcion',estado_version:2,lineas:[]}));
 assert.equal(moved.estado,'recepcion');assert.equal(moved.cost_review_accionable,false);assert.equal(moved.cost_lines[0].accionable,false);assert.deepEqual(moved.cost_review,{pendientes:1});
 const back=withOrderState(moved,row('o1',{estado:'completada'}));
 assert.equal(back.cost_lines[0].accionable,true);assert.equal(back.cost_lines[1].accionable,false);
});
