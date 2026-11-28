export const normalizeOrderText=value=>String(value??'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLocaleLowerCase('es').trim();
// Estados manuales de la orden, en el orden del flujo; aún sin reglas de transición.
export const ORDER_STATES=[['borrador','Borrador'],['enviada','Enviada'],['recibida','Recibida'],['aprobada','Aprobada'],['transito','Tránsito'],['recepcion','Recepción'],['completada','Completada']];
const stateLabels=Object.fromEntries(ORDER_STATES);
export const orderState=value=>stateLabels[value]||String(value||'Sin estado');
export const orderStateClass=value=>'badge order-state order-state-'+(stateLabels[value]?value:'otro');
export const orderStateRank=value=>{const index=ORDER_STATES.findIndex(([key])=>key===value);return index<0?ORDER_STATES.length:index;};
export function matchesOrder(row,filters){
 return (!filters.from||row.fecha>=filters.from)&&(!filters.to||row.fecha<=filters.to)&&(!filters.currency||row.moneda===filters.currency)&&(!filters.status||row.estado===filters.status)&&(!filters.node||row.nodo_id===filters.node)&&normalizeOrderText([row.numero,row.proveedor].join(' ')).includes(normalizeOrderText(filters.search));
}
export function validateOrder(row,company){
 if(!row||typeof row.id!=='string'||row.company_id!==company||row.clase!=='orden_compra'||typeof row.fecha!=='string'||typeof row.proveedor!=='string'||typeof row.moneda!=='string'||!/^\d+(?:\.\d+)?$/.test(String(row.total))||typeof row.estado!=='string')throw new Error('invalid_order_response');
 return row;
}
export async function loadOrderDirectory({request,endpoint,tenant,company,isCurrent,estado}){
 if(estado&&!stateLabels[estado])throw new Error('invalid_order_state');
 const rows=new Map(),cursors=new Set();let after=null,pages=0;
 do{
  if(!isCurrent())return null;
  if(++pages>200||after&&cursors.has(after))throw new Error('order_directory_incomplete');
  if(after)cursors.add(after);
  const query=new URLSearchParams({company_id:company,limit:'100',...(estado?{estado}:{}),...(after?{after}:{})});
  const result=await request(endpoint+'?'+query,{headers:{'X-MasterERP-Tenant-Id':tenant}});
  if(!isCurrent())return null;
  const data=result?.data;
  if(!Array.isArray(data?.items)||!(data.next_cursor===null||typeof data.next_cursor==='string'))throw new Error('invalid_order_response');
  for(const row of data.items){if(estado&&row.estado!==estado)throw new Error('invalid_order_response');rows.set(validateOrder(row,company).id,row);}
  after=data.next_cursor;
 }while(after);
 return [...rows.values()];
}
export async function readOrder({request,endpoint,tenant,company,id,isCurrent}){
 const result=await request(endpoint+'/'+encodeURIComponent(id)+'?'+new URLSearchParams({company_id:company}),{headers:{'X-MasterERP-Tenant-Id':tenant}});
 if(!isCurrent())return null;
 const order=validateOrder(result?.data,company);
 if(order.id!==id||!Array.isArray(order.lineas))throw new Error('invalid_order_response');
 return order;
}
export async function updateOrderState({request,endpoint,tenant,company,id,estado}){
 if(!stateLabels[estado])throw new Error('invalid_order_state');
 const result=await request(endpoint+'/'+encodeURIComponent(id)+'/estado',{method:'PATCH',headers:{'X-MasterERP-Tenant-Id':tenant,'Content-Type':'application/json'},body:JSON.stringify({company_id:company,estado})});
 const order=validateOrder(result?.data,company);
 if(order.id!==id||order.estado!==estado)throw new Error('invalid_order_response');
 return order;
}
// Nodos de la empresa: tabla operaciones.nodos, vía el directorio de nodos existente (GET /v1/companies/{id}/nodes).
export async function loadCompanyNodes({request,apiBase,tenant,company,isCurrent=()=>true}){
 const result=await request(apiBase+'/v1/companies/'+encodeURIComponent(company)+'/nodes?limit=100',{headers:{'X-Tenant-Id':tenant}});
 if(!isCurrent())return null;
 const items=result?.items;
 if(!Array.isArray(items)||items.some(n=>!n||typeof n.id!=='string'||typeof n.name!=='string'||!n.name.trim()))throw new Error('invalid_nodes_response');
 if(items.some(n=>n.company_id&&n.company_id!==company))throw new Error('invalid_nodes_response');
 return items.map(n=>({id:n.id,name:n.name.trim(),status:n.status}));
}
// Opciones del filtro Nodo: nodos activos de la empresa y, aunque estén archivados o fuera de la página, los que tienen órdenes.
export function nodeOptions(nodes,orders){
 const options=new Map();
 for(const node of nodes)if(node.status!=='ARCHIVED')options.set(node.id,node.name);
 const known=new Map(nodes.map(node=>[node.id,node.name]));
 for(const row of orders)if(row.nodo_id&&!options.has(row.nodo_id))options.set(row.nodo_id,known.get(row.nodo_id)||row.nodo||row.nodo_id);
 return [...options].map(([id,name])=>({id,name})).sort((a,b)=>a.name.localeCompare(b.name,'es'));
}
