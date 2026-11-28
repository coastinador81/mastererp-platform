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
