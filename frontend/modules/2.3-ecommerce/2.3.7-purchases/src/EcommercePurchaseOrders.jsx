import React,{useEffect,useState} from 'react';
import OrderDirectoryFilters from '../../../2.2-finance/2.2.1-administration/2.2.1.2-gestion-compras/screens/purchases/OrderDirectoryFilters.jsx';
import {matchesOrder,orderState,orderStateClass,ORDER_STATES} from '../../../2.2-finance/2.2.1-administration/2.2.1.2-gestion-compras/screens/purchases/purchaseOrders.mjs';
import {amount,date} from '../../../2.2-finance/2.2.1-administration/2.2.1.1-gestion-comercial/2.2.1.1.3-ventas/screens/list/salesFormat.mjs';
import '../../../2.2-finance/2.2.1-administration/2.2.1.2-gestion-compras/screens/purchases/purchaseOrders.css';
import {purchaseOrdersEndpoint,loadCompletedOrders,readPurchaseOrder,savePurchaseOrderState,costBadge,hasCostAlert,matchesCostFilter,costState,costStateClass,costDifference,currencyLabel,buildCostDecisions,applyCostReview,withOrderState} from './ecommercePurchaseOrders.mjs';
import './ecommercePurchaseOrders.css';
// Catálogo > Orden de compra: órdenes completadas de la empresa activa (como Compras de Finanzas), cambio manual de estado
// y revisión del costo de cada producto contra el costo del catálogo (Database 139).
const base='purchase-orders';
const empty={from:'',to:'',currency:'',status:'',search:''};
const errors={401:'Tu sesión ha finalizado. Vuelve a acceder.',403:'No tienes acceso a las órdenes de compra de esta empresa.',404:'Las órdenes de compra aún no están disponibles en este entorno o la orden no existe.',503:'No se pudieron consultar las órdenes. Puedes reintentar.'};
const costErrors={400:'La decisión no es válida para esta línea. Pulsa Actualizar e inténtalo de nuevo.',401:'Tu sesión ha finalizado. Vuelve a acceder.',403:'No tienes acceso para revisar los costos de esta orden.',404:'La revisión de costos aún no está disponible en este entorno o la orden no existe.',503:'No se pudo guardar la revisión. Puedes reintentar.'};
const costConflicts={stale_version:'El producto o la línea cambió mientras revisabas. Pulsa Actualizar e inténtalo de nuevo.',order_not_completed:'Solo se pueden revisar costos de órdenes Completadas.',idempotency_conflict:'La revisión ya se envió con otros datos. Pulsa Actualizar.'};
const costError=error=>error.status===409?costConflicts[error.code]||costConflicts.stale_version:costErrors[error.status]||'No se pudo guardar la revisión. Puedes reintentar.';
const statusErrors={400:'El estado elegido no es válido.',401:'Tu sesión ha finalizado. Vuelve a acceder.',403:'No tienes acceso para cambiar el estado de esta orden.',404:'El cambio de estado aún no está disponible en este entorno o la orden no existe.',409:'La orden cambió mientras guardabas. Pulsa Actualizar e inténtalo de nuevo.',503:'No se pudo guardar el estado. Puedes reintentar.'};
export default function EcommercePurchaseOrders({runtime,path,navigate}){
 const {api,tenant,company,request}=runtime,endpoint=purchaseOrdersEndpoint(api);
 const id=path.split('/').filter(Boolean)[1]||null;
 const [reload,setReload]=useState(0),[state,setState]=useState({scope:null,data:null,error:null}),[draft,setDraft]=useState(empty),[filters,setFilters]=useState(empty),[filterError,setFilterError]=useState(''),[page,setPage]=useState(0);
 const [status,setStatus]=useState({value:'',busy:false,error:'',saved:''});
 const [cost,setCost]=useState({busy:false,error:'',saved:''}),[costFilter,setCostFilter]=useState('');
 const scope=JSON.stringify([tenant,company,id,reload]);
 useEffect(()=>{
  if(!tenant||!company)return;
  let live=true;setState({scope,data:null,error:null});setDraft(empty);setFilters(empty);setFilterError('');setPage(0);
  const load=id?readPurchaseOrder:loadCompletedOrders;
  load({request,endpoint,tenant,company,id,isCurrent:()=>live}).then(data=>{if(live&&data!==null)setState({scope,data,error:null});}).catch(error=>{if(!live||error.name==='AbortError')return;setState({scope,data:null,error:errors[error.status]||'No se pudo completar la lectura de órdenes. No se muestran resultados parciales.'});});
  return()=>{live=false;};
 },[scope]);
 const current=state.scope===scope?state:{data:null,error:null};
 const order=id&&current.data&&!Array.isArray(current.data)?current.data:null;
 useEffect(()=>{setStatus({value:order?.estado||'',busy:false,error:'',saved:''});setCost({busy:false,error:'',saved:''});},[id,order?.id]);
 const change=(name,value)=>{const next={...draft,[name]:value};setDraft(next);if(next.from&&next.to&&next.to<next.from){setFilterError('La fecha hasta debe ser igual o posterior a la fecha desde.');return;}setFilterError('');setFilters(next);setPage(0);};
 const go=(event,value)=>{if(event.button!==0||event.ctrlKey||event.metaKey||event.shiftKey||event.altKey)return;event.preventDefault();navigate(value);};
 const openRow=(event,row)=>{if(event.button!==0||event.ctrlKey||event.metaKey||event.shiftKey||event.altKey||event.target.closest('a,button,input,select,textarea,[contenteditable=true]')||window.getSelection()?.toString())return;navigate(base+'/'+row.id);};
 const saveStatus=async event=>{
  event.preventDefault();
  if(status.busy||!order||!status.value||status.value===order.estado)return;
  const target=scope;setStatus(s=>({...s,busy:true,error:'',saved:''}));
  try{
   const updated=await savePurchaseOrderState({request,endpoint,tenant,company,id,estado:status.value,version:order.estado_version});
   setState(st=>st.scope===target?{...st,data:withOrderState(st.data,updated)}:st);
   setStatus({value:updated.estado,busy:false,error:'',saved:'Estado guardado: '+orderState(updated.estado)+'.'});
  }catch(error){setStatus(s=>({...s,busy:false,error:statusErrors[error.status]||'No se pudo guardar el estado. Puedes reintentar.'}));}
 };
 // Revisión de costo: acción por línea o masiva (Actualizar precio / Dejar así), en una sola transacción.
 const decide=async(action,ids=null)=>{
  if(cost.busy||!order)return;
  const {decisions,skipped}=buildCostDecisions(order.cost_lines,action,ids);
  if(!decisions.length)return;
  if(!ids){
   const text=action==='actualizar'?'Se actualizará el costo en catálogo de '+decisions.length+(decisions.length===1?' producto':' productos')+' con el precio de esta orden. El precio de venta no cambia.':'Se dejarán así '+decisions.length+(decisions.length===1?' línea':' líneas')+'; la decisión es definitiva.';
   if(!window.confirm(text+' ¿Continuar?'))return;
  }
  const target=scope;setCost({busy:true,error:'',saved:''});
  try{
   const updated=await applyCostReview({request,endpoint,tenant,company,id,decisions});
   setState(st=>st.scope===target?{...st,data:updated}:st);
   const done=action==='actualizar'?(decisions.length===1?'Costo de catálogo actualizado.':decisions.length+' costos de catálogo actualizados.'):(decisions.length===1?'Línea dejada así.':decisions.length+' líneas dejadas así.');
   setCost({busy:false,error:'',saved:done+(skipped.length?' Hay líneas del mismo producto pendientes: revísalas una a una.':'')});
  }catch(error){setCost({busy:false,error:costError(error),saved:''});}
 };
 const items=!id&&Array.isArray(current.data)?current.data:[],filtered=items.filter(row=>matchesOrder(row,filters)&&matchesCostFilter(row,costFilter));
 const alerts=items.filter(hasCostAlert).length;
 // Sin la migración 139 el detalle no trae cost_lines: se muestran las líneas sin comparación.
 const costAvailable=Array.isArray(order?.cost_lines),costLines=costAvailable?order.cost_lines:(Array.isArray(order?.lineas)?order.lineas:[]).map((line,index)=>({...line,linea_id:line.id||'linea-'+index,moneda_orden:order.moneda,estado_costo:null,accionable:false})),pendingLines=costLines.filter(line=>line.accionable);
 const maxPage=Math.max(0,Math.ceil(filtered.length/10)-1),activePage=Math.min(page,maxPage),rows=filtered.slice(activePage*10,activePage*10+10);
 const selected=status.value||order?.estado;
 return <section className="purchase-orders-directory" aria-labelledby="ecommerce-purchase-orders-title">
  <p className="supplier-breadcrumb">E-commerce <span>/</span> Catálogo <span>/</span> Orden de compra</p>
  <header className="page-heading"><div>{id&&<a href={'#/'+base} onClick={e=>go(e,base)}>Volver a órdenes</a>}<h1 id="ecommerce-purchase-orders-title">{id?(order?.numero||'Detalle de la orden'):'Orden de compra'}</h1><p>{id?'Detalle de la orden de compra de la empresa activa.':'Órdenes de compra completadas de la empresa activa.'}</p></div><div className="actions"><button type="button" className="secondary" onClick={()=>setReload(x=>x+1)} disabled={!current.error&&current.data===null}>Actualizar</button></div></header>
  <p className="notice">{id?'Puedes cambiar el estado de la orden manualmente; por ahora no hay reglas de transición entre estados.':'Aquí aparecen las órdenes cuyo estado es Completada. La columna Costos avisa cuando el precio de algún producto no coincide con el costo del catálogo.'}</p>
  {current.error?<div className="notice error" role="alert">{current.error}</div>:current.data===null?<p role="status">Cargando órdenes de compra...</p>:id&&order?<>
   <section className="panel"><h2>Información general</h2><dl className="order-directory-detail">{[['Referencia',order.numero||'Sin referencia'],['Proveedor',order.proveedor],['Fecha',date(order.fecha)],['Nodo',order.nodo||'—'],['Estado',<span className={orderStateClass(order.estado)}>{orderState(order.estado)}</span>],['Moneda',order.moneda==='VES'?'Bs.':order.moneda],['Total',amount(order.total)],['Total en moneda base',(order.moneda_base||'')+' '+amount(order.total_base)],['Tipo de cambio',order.tipo_cambio||'—'],['Fecha y fuente del cambio',date(order.cambio_fecha)+' / '+(order.cambio_fuente||'—')]].map(([name,value])=><div key={name}><dt>{name}</dt><dd>{value}</dd></div>)}</dl></section>
   <section className="panel order-state-panel" aria-labelledby="ecommerce-order-state-title"><h2 id="ecommerce-order-state-title">Estado de la orden</h2>
    <form className="order-state-form" onSubmit={saveStatus}>
     <label>Nuevo estado<select aria-label="Nuevo estado" value={selected} disabled={status.busy} onChange={e=>setStatus({value:e.target.value,busy:false,error:'',saved:''})}>{!ORDER_STATES.some(([value])=>value===order.estado)&&<option value={order.estado}>{orderState(order.estado)}</option>}{ORDER_STATES.map(([value,label])=><option key={value} value={value}>{label}</option>)}</select></label>
     <button type="submit" disabled={status.busy||selected===order.estado}>{status.busy?'Guardando…':'Guardar'}</button>
     <p className="order-state-current">Estado actual <span className={orderStateClass(order.estado)}>{orderState(order.estado)}</span>{order.estado_manual?' · fijado manualmente':''}</p>
    </form>
    {status.error&&<p className="notice error" role="alert">{status.error}</p>}
    {status.saved&&<p className="notice order-state-saved" role="status">{status.saved}</p>}
   </section>
   <section className="panel cost-review-panel" aria-labelledby="ecommerce-cost-review-title">
    <div className="cost-review-heading"><div><h2 id="ecommerce-cost-review-title">Productos y revisión de costo</h2><p className="cost-review-summary">{!costAvailable?'La revisión de costos aún no está disponible en este entorno.':pendingLines.length?<span className="badge cost-alert" role="status">⚠ {pendingLines.length===1?'1 línea con diferencia de costo pendiente':pendingLines.length+' líneas con diferencia de costo pendientes'}</span>:costLines.some(line=>line.estado_costo==='diferente')?'Hay diferencias de costo, pero solo se pueden decidir con la orden en estado Completada.':'Sin diferencias de costo pendientes.'}</p></div>
     {pendingLines.length>0&&<div className="actions cost-review-bulk"><button type="button" disabled={cost.busy} onClick={()=>decide('actualizar')}>Actualizar todos</button><button type="button" className="secondary" disabled={cost.busy} onClick={()=>decide('dejar')}>Dejar todos así</button></div>}</div>
    <p className="cost-review-help">Se comparan solo los productos ligados al catálogo. Actualizar precio cambia el costo del producto en catálogo (no el precio de venta); Dejar así cierra la línea de forma definitiva.</p>
    {cost.error&&<p className="notice error" role="alert">{cost.error}</p>}
    {cost.saved&&<p className="notice order-state-saved" role="status">{cost.saved}</p>}
    <div className="table-scroll"><table><caption className="order-directory-sr">Comparación de costo por producto</caption><thead><tr><th>Producto</th><th>Cantidad</th><th>Costo en la orden</th><th>Costo en catálogo</th><th>Diferencia</th><th>Estado</th><th>Acciones</th></tr></thead><tbody>{costLines.map(line=>{const diff=costDifference(line);return <tr key={line.linea_id} className={line.accionable?'cost-row-pending':undefined}>
     <td>{line.producto_id?<><strong>{line.producto_nombre||line.descripcion}</strong><span className="cost-muted">{line.producto_codigo}</span></>:<>{line.descripcion}<span className="cost-muted">Sin producto ligado</span></>}</td>
     <td>{amount(line.cantidad,0)}</td>
     <td>{currencyLabel(line.moneda_orden)} {amount(line.precio_unitario)}</td>
     <td>{line.costo_catalogo==null?'—':<>{currencyLabel(line.moneda_catalogo)} {amount(line.costo_catalogo)}{line.conversion&&line.costo_catalogo_en_moneda_orden!=null&&<span className="cost-muted">≈ {currencyLabel(line.moneda_orden)} {amount(line.costo_catalogo_en_moneda_orden)}</span>}</>}</td>
     <td>{diff&&line.estado_costo!=='igual'?<span className={'cost-diff cost-diff-'+diff.direction}>{diff.arrow} {amount(Math.abs(diff.value))}{diff.pct!=null&&' ('+(diff.pct>0?'+':diff.pct<0?'−':'')+amount(Math.abs(diff.pct))+' %)'}</span>:'—'}</td>
     <td><span className={costStateClass(line.estado_costo)}>{costState(line.estado_costo)}</span>{line.revision?.decision==='actualizado'&&<span className="cost-muted">Antes {currencyLabel(line.revision.moneda_catalogo)} {amount(line.revision.costo_catalogo_antes)} → {amount(line.revision.costo_catalogo_nuevo)}</span>}</td>
     <td>{line.accionable?<div className="cost-actions"><button type="button" disabled={cost.busy} onClick={()=>decide('actualizar',[line.linea_id])}>Actualizar precio</button><button type="button" className="secondary" disabled={cost.busy} onClick={()=>decide('dejar',[line.linea_id])}>Dejar así</button></div>:'—'}</td>
    </tr>;})}</tbody></table></div>{!costLines.length&&<p className="empty">La orden no tiene líneas.</p>}
   </section>
  </>:<>
   <OrderDirectoryFilters draft={draft} change={change} items={items} error={filterError}/>
   <div className="cost-filter-bar"><label>Costos<select aria-label="Filtrar por alerta de costos" value={costFilter} onChange={e=>{setCostFilter(e.target.value);setPage(0);}}><option value="">Todas las órdenes</option><option value="alert">Con alerta de costos</option></select></label>{alerts>0&&<span className="badge cost-alert" role="status">⚠ {alerts===1?'1 orden con diferencias de costo pendientes':alerts+' órdenes con diferencias de costo pendientes'}</span>}</div>
   <div className="panel"><div className="table-scroll"><table><caption className="order-directory-sr">Órdenes de compra completadas</caption><thead><tr><th>Referencia</th><th>Fecha</th><th>Nodo</th><th>Proveedor</th><th>Moneda</th><th>Importe total</th><th>Estado</th><th>Costos</th></tr></thead><tbody>{rows.map(row=><tr key={row.id} className="order-directory-row" onClick={e=>openRow(e,row)}><td><a href={'#/'+base+'/'+row.id} onClick={e=>go(e,base+'/'+row.id)}>{row.numero||'Sin referencia'}</a></td><td>{date(row.fecha)}</td><td>{row.nodo||'—'}</td><td>{row.proveedor}</td><td>{row.moneda==='VES'?'Bs.':row.moneda}</td><td>{amount(row.total)}</td><td><span className={orderStateClass(row.estado)}>{orderState(row.estado)}</span></td><td>{(badge=>badge.kind==='none'?<span className="cost-muted-inline">{badge.text}</span>:<span className={'badge cost-badge cost-badge-'+badge.kind}>{badge.kind==='alert'?'⚠ ':''}{badge.text}</span>)(costBadge(row))}</td></tr>)}</tbody></table></div>
   {!rows.length&&<p className="empty" role="status">{items.length?(costFilter?'No hay órdenes con alerta de costos que coincidan con los filtros.':'No hay órdenes que coincidan con los filtros.'):'No hay órdenes de compra completadas en esta empresa.'}</p>}
   <div className="pagination"><span role="status">{filtered.length} órdenes</span><div className="order-directory-pages"><button type="button" className="secondary" disabled={activePage===0} onClick={()=>setPage(x=>Math.max(0,x-1))}>Anterior</button><button type="button" className="secondary" disabled={activePage===maxPage} onClick={()=>setPage(x=>x+1)}>Siguiente</button></div></div></div>
  </>}
 </section>;
}
