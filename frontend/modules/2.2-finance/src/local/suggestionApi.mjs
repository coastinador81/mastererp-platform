import {config} from '../../../../app-shell/src/session.jsx';
import {savedSelection} from '../../../../app-shell/src/workspaceContext.mjs';
import {authorizedFetch,hasStoredSession,restoreSession} from '../../../../shared/auth/cognito.mjs';
import {resolveSuggestionContext} from './suggestionNodes.mjs';

const keys=new Map();
const message=error=>({401:'Tu sesión ha terminado. Vuelve a acceder.',403:'No tienes permiso para esta operación.',404:'El servicio de sugerencias todavía no está desplegado o el registro no está disponible.',409:'La sugerencia cambió o ya fue decidida. Recarga sus datos antes de reintentar.',400:'Revisa las cantidades, los costos y la tasa de cambio. La orden y sus precios se conservarán en una sola moneda.'}[error.status]||'No se pudo completar la operación. El borrador se conserva.');
async function scope(){
 if(!hasStoredSession(config)||!await restoreSession(config))throw Object.assign(new Error('Accede a Finanzas para consultar las sugerencias guardadas.'),{status:401});
 return resolveSuggestionContext({request:authorizedFetch,identityApi:config.apiUrl,selection:savedSelection()});
}
export async function readSavedSuggestions(){
 const context=await scope(),items=[];let after='';
 do{
  const query=new URLSearchParams({company_id:context.company,limit:'100'});if(after)query.set('after',after);
  let result;
  try{
   result=await authorizedFetch(config.adminApiUrl+'/v1/administration/compras/sugerencias?'+query,{headers:{'X-MasterERP-Tenant-Id':context.tenant}});
  }catch(error){
   if(error.status===404)throw new Error('Sugerencias de compras pendiente de despliegue en DEV. La API todavía no ofrece este listado; no se pudieron consultar registros guardados. Los borradores locales no están guardados en la base de datos.');
   throw error;
  }
  if(!Array.isArray(result.data?.items))throw new Error('Respuesta de sugerencias inválida.');
  items.push(...result.data.items);after=result.data.next_cursor||'';
  if(items.length>=2000&&after)throw new Error('El listado supera 2.000 sugerencias; se necesita búsqueda del servidor.');
 }while(after);
 return {scope:context.scope,items};
}
export async function readCurrentUsdVesRate(){
 const context=await scope();
 return authorizedFetch(config.apiUrl+'/v1/exchange-rates/current',{headers:{'X-Tenant-Id':context.tenant}});
}
export async function writeSuggestion(action,row,approvalMetadata={}){
 try{
  const selectionBefore=JSON.stringify(savedSelection()),context=await scope();
  if(context.tenant!==row.tenantId||context.company!==row.companyId)throw Object.assign(new Error('El contexto de la sugerencia no corresponde al espacio activo.'),{status:403});
  const payload=action==='create'?{date:row.date,node_id:row.node,supplier_id:row.supplierId,origin_role:row.originRole,reason:row.reason,...(row.originRole==='jefe_compras'?{approval_mode:'on_create'}:{}),lines:row.lines.map(l=>({product_id:l.id,quantity:String(l.quantity),...(row.originRole==='operador_nodo'&&l.operatorQuantity!=null?{operator_quantity:String(l.operatorQuantity)}:{})}))}:action==='update'?{lines:row.lines.map(l=>({product_id:l.id,quantity:String(l.quantity)}))}:action==='approve'?approvalMetadata:{};
  const method=action==='cancel'?'DELETE':action==='update'?'PATCH':'POST';
  const body={company_id:context.company,payload,...(action==='create'?{}:{version:row.version})};
  const identity=JSON.stringify([context.scope,row.id,action,row.version,body]);
  if(!keys.has(identity))keys.set(identity,crypto.randomUUID());
  const path=action==='create'?'':'/'+encodeURIComponent(row.id)+(action==='approve'?'/aprobar':'');
  const result=await authorizedFetch(config.adminApiUrl+'/v1/administration/compras/sugerencias'+path,{method,headers:{'Content-Type':'application/json','X-MasterERP-Tenant-Id':context.tenant,'Idempotency-Key':keys.get(identity)},body:JSON.stringify(body)});
  if(JSON.stringify(savedSelection())!==selectionBefore)throw new Error('El contexto cambió durante la operación. Comprueba el resultado en la empresa original antes de reintentar.');
  if(action==='create'&&row.originRole==='jefe_compras'&&(result.data?.status!=='aprobada'||!result.data?.orderId))throw new Error('El servidor no confirmó la compra aprobada. Tus datos se conservan.');
  if(!result.data?.id||result.data.localOnly!==false||action==='approve'&&!result.data.orderId)throw new Error('El servidor no confirmó el resultado; reintenta con el mismo contenido.');
  return result.data;
 }catch(error){if(error.status)throw new Error(message(error));throw error;}
}
export function suggestionApiError(error){return error.status?message(error):error.message;}
