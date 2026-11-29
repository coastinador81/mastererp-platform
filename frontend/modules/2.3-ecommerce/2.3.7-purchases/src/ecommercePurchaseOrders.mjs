import {loadOrderDirectory,readOrder,validateOrder,ORDER_STATES} from '../../../2.2-finance/2.2.1-administration/2.2.1.2-gestion-compras/screens/purchases/purchaseOrders.mjs';
// Contrato propio de Ecommerce (Lambda mastererp-<env>-ecommerce-purchases); misma forma que Compras de Finanzas.
export const ECOMMERCE_PURCHASES_PATH='/v1/ecommerce/purchases/orders';
export const purchaseOrdersEndpoint=api=>String(api||'').replace(/\/+$/,'')+ECOMMERCE_PURCHASES_PATH;
const known=new Set(ORDER_STATES.map(([value])=>value));
// El servidor ya filtra Completada; aun así se rechaza cualquier fila de otro estado.
export async function loadCompletedOrders(options){
 const rows=await loadOrderDirectory(options);
 if(rows&&rows.some(row=>row.estado!=='completada'))throw new Error('invalid_order_response');
 return rows;
}
export const readPurchaseOrder=readOrder;
// Igual que updateOrderState de Finanzas, pero envía estado_version para el control optimista (409 stale_version).
export async function savePurchaseOrderState({request,endpoint,tenant,company,id,estado,version}){
 if(!known.has(estado))throw new Error('invalid_order_state');
 const body={company_id:company,estado,...(Number.isInteger(version)&&version>=0?{estado_version:version}:{})};
 const result=await request(endpoint+'/'+encodeURIComponent(id)+'/estado',{method:'PATCH',headers:{'X-MasterERP-Tenant-Id':tenant,'Content-Type':'application/json'},body:JSON.stringify(body)});
 const order=validateOrder(result?.data,company);
 if(order.id!==id||order.estado!==estado)throw new Error('invalid_order_response');
 return order;
}
// Revisión de costo (Database 139): cada línea ligada a un producto se compara con atributos.cost_price del catálogo.
export const COST_STATES=[['diferente','Diferente'],['igual','Igual'],['actualizado','Costo actualizado'],['dejado','Dejado así'],['sin_vinculo','Sin producto ligado'],['sin_costo','Sin costo en catálogo'],['sin_tasa','Sin tasa de cambio']];
const costLabels=Object.fromEntries(COST_STATES);
export const costState=value=>costLabels[value]||'—';
export const costStateClass=value=>'badge cost-state cost-state-'+(costLabels[value]?value.replace('_','-'):'otro');
const count=value=>Number.isInteger(value)&&value>=0?value:0;
// Resumen para el listado: alerta si hay líneas con diferencia pendientes de decidir.
export function costBadge(row){
 const review=row?.cost_review;
 if(!review||typeof review!=='object')return {kind:'none',text:'—'};
 const pending=count(review.pendientes);
 if(pending>0)return {kind:'alert',text:pending===1?'1 línea con diferencia':pending+' líneas con diferencia'};
 if(count(review.actualizados)+count(review.dejados)>0)return {kind:'reviewed',text:'Revisado'};
 if(count(review.iguales)>0)return {kind:'ok',text:'Sin diferencias'};
 return {kind:'none',text:'Sin productos ligados'};
}
export const hasCostAlert=row=>count(row?.cost_review?.pendientes)>0;
export const matchesCostFilter=(row,value)=>value!=='alert'||hasCostAlert(row);
export const currencyLabel=value=>value==='VES'?'Bs.':String(value||'');
// Diferencia con flecha: ↑ la orden cuesta más que el catálogo, ↓ cuesta menos.
export function costDifference(line){
 const value=Number(line?.diferencia),pct=line?.diferencia_pct;
 if(line?.diferencia==null||!Number.isFinite(value))return null;
 return {direction:value>0?'up':value<0?'down':'same',arrow:value>0?'↑':value<0?'↓':'=',value,pct:pct==null?null:Number(pct)};
}
// Decisiones de la acción masiva: solo líneas accionables; un producto solo se actualiza una vez por envío.
export function buildCostDecisions(lines,action,ids=null){
 if(action!=='actualizar'&&action!=='dejar')throw new Error('invalid_cost_action');
 const wanted=ids?new Set(ids):null,products=new Set(),decisions=[],skipped=[];
 for(const line of Array.isArray(lines)?lines:[]){
  if(!line?.accionable||line.estado_costo!=='diferente'||(wanted&&!wanted.has(line.linea_id)))continue;
  if(action==='actualizar'){
   if(products.has(line.producto_id)){skipped.push(line.linea_id);continue;}
   products.add(line.producto_id);
   if(!Number.isInteger(line.producto_version))throw new Error('invalid_cost_line');
   decisions.push({line_id:line.linea_id,action,expected_product_version:line.producto_version});
  }else decisions.push({line_id:line.linea_id,action});
 }
 return {decisions,skipped};
}
export function newIdempotencyKey(){
 const random=globalThis.crypto?.randomUUID?globalThis.crypto.randomUUID():Date.now().toString(36)+'-'+Math.random().toString(36).slice(2);
 return 'cost-review-'+random;
}
function validateCostOrder(order,company,id){
 const valid=validateOrder(order,company);
 if(valid.id!==id||!Array.isArray(valid.cost_lines)||!valid.cost_review||typeof valid.cost_review!=='object')throw new Error('invalid_order_response');
 return valid;
}
// POST /orders/{id}/cost-review: aplica decisiones en una sola transacción y devuelve el detalle actualizado.
export async function applyCostReview({request,endpoint,tenant,company,id,decisions,key=newIdempotencyKey()}){
 if(!Array.isArray(decisions)||!decisions.length||decisions.length>200)throw new Error('invalid_cost_decisions');
 const result=await request(endpoint+'/'+encodeURIComponent(id)+'/cost-review',{method:'POST',headers:{'X-MasterERP-Tenant-Id':tenant,'Content-Type':'application/json','Idempotency-Key':key},body:JSON.stringify({company_id:company,decisions})});
 return validateCostOrder(result?.data,company,id);
}
// Tras cambiar el estado, las acciones de costo solo siguen disponibles si la orden queda Completada.
export function withOrderState(order,updated){
 const actionable=updated.estado==='completada';
 return {...order,...updated,cost_review:order.cost_review,cost_review_accionable:actionable,
  cost_lines:Array.isArray(order.cost_lines)?order.cost_lines.map(line=>({...line,accionable:actionable&&line.estado_costo==='diferente'})):order.cost_lines};
}
