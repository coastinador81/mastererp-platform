import React,{useEffect,useState} from 'react';
import OrderDirectoryFilters from '../../../2.2-finance/2.2.1-administration/2.2.1.2-gestion-compras/screens/purchases/OrderDirectoryFilters.jsx';
import {matchesOrder,orderState,orderStateClass,ORDER_STATES} from '../../../2.2-finance/2.2.1-administration/2.2.1.2-gestion-compras/screens/purchases/purchaseOrders.mjs';
import {amount,date} from '../../../2.2-finance/2.2.1-administration/2.2.1.1-gestion-comercial/2.2.1.1.3-ventas/screens/list/salesFormat.mjs';
import '../../../2.2-finance/2.2.1-administration/2.2.1.2-gestion-compras/screens/purchases/purchaseOrders.css';
import {purchaseOrdersEndpoint,loadCompletedOrders,readPurchaseOrder,savePurchaseOrderState} from './ecommercePurchaseOrders.mjs';
// Catálogo > Orden de compra: órdenes completadas de la empresa activa (como Compras de Finanzas) y cambio manual de estado.
const base='purchase-orders';
const empty={from:'',to:'',currency:'',status:'',search:''};
const errors={401:'Tu sesión ha finalizado. Vuelve a acceder.',403:'No tienes acceso a las órdenes de compra de esta empresa.',404:'Las órdenes de compra aún no están disponibles en este entorno o la orden no existe.',503:'No se pudieron consultar las órdenes. Puedes reintentar.'};
const statusErrors={400:'El estado elegido no es válido.',401:'Tu sesión ha finalizado. Vuelve a acceder.',403:'No tienes acceso para cambiar el estado de esta orden.',404:'El cambio de estado aún no está disponible en este entorno o la orden no existe.',409:'La orden cambió mientras guardabas. Pulsa Actualizar e inténtalo de nuevo.',503:'No se pudo guardar el estado. Puedes reintentar.'};
export default function EcommercePurchaseOrders({runtime,path,navigate}){
 const {api,tenant,company,request}=runtime,endpoint=purchaseOrdersEndpoint(api);
 const id=path.split('/').filter(Boolean)[1]||null;
 const [reload,setReload]=useState(0),[state,setState]=useState({scope:null,data:null,error:null}),[draft,setDraft]=useState(empty),[filters,setFilters]=useState(empty),[filterError,setFilterError]=useState(''),[page,setPage]=useState(0);
 const [status,setStatus]=useState({value:'',busy:false,error:'',saved:''});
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
 useEffect(()=>{setStatus({value:order?.estado||'',busy:false,error:'',saved:''});},[id,order?.id]);
 const change=(name,value)=>{const next={...draft,[name]:value};setDraft(next);if(next.from&&next.to&&next.to<next.from){setFilterError('La fecha hasta debe ser igual o posterior a la fecha desde.');return;}setFilterError('');setFilters(next);setPage(0);};
 const go=(event,value)=>{if(event.button!==0||event.ctrlKey||event.metaKey||event.shiftKey||event.altKey)return;event.preventDefault();navigate(value);};
 const openRow=(event,row)=>{if(event.button!==0||event.ctrlKey||event.metaKey||event.shiftKey||event.altKey||event.target.closest('a,button,input,select,textarea,[contenteditable=true]')||window.getSelection()?.toString())return;navigate(base+'/'+row.id);};
 const saveStatus=async event=>{
  event.preventDefault();
  if(status.busy||!order||!status.value||status.value===order.estado)return;
  const target=scope;setStatus(s=>({...s,busy:true,error:'',saved:''}));
  try{
   const updated=await savePurchaseOrderState({request,endpoint,tenant,company,id,estado:status.value,version:order.estado_version});
   setState(st=>st.scope===target?{...st,data:{...st.data,...updated}}:st);
   setStatus({value:updated.estado,busy:false,error:'',saved:'Estado guardado: '+orderState(updated.estado)+'.'});
  }catch(error){setStatus(s=>({...s,busy:false,error:statusErrors[error.status]||'No se pudo guardar el estado. Puedes reintentar.'}));}
 };
 const items=!id&&Array.isArray(current.data)?current.data:[],filtered=items.filter(row=>matchesOrder(row,filters));
 const maxPage=Math.max(0,Math.ceil(filtered.length/10)-1),activePage=Math.min(page,maxPage),rows=filtered.slice(activePage*10,activePage*10+10);
 const selected=status.value||order?.estado;
 return <section className="purchase-orders-directory" aria-labelledby="ecommerce-purchase-orders-title">
  <p className="supplier-breadcrumb">E-commerce <span>/</span> Catálogo <span>/</span> Orden de compra</p>
  <header className="page-heading"><div>{id&&<a href={'#/'+base} onClick={e=>go(e,base)}>Volver a órdenes</a>}<h1 id="ecommerce-purchase-orders-title">{id?(order?.numero||'Detalle de la orden'):'Orden de compra'}</h1><p>{id?'Detalle de la orden de compra de la empresa activa.':'Órdenes de compra completadas de la empresa activa.'}</p></div><div className="actions"><button type="button" className="secondary" onClick={()=>setReload(x=>x+1)} disabled={!current.error&&current.data===null}>Actualizar</button></div></header>
  <p className="notice">{id?'Puedes cambiar el estado de la orden manualmente; por ahora no hay reglas de transición entre estados.':'Aquí aparecen las órdenes cuyo estado es Completada. Haz clic en una para ver su detalle y cambiar su estado.'}</p>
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
   <section className="panel"><h2>Productos y servicios</h2><div className="table-scroll"><table><caption className="order-directory-sr">Detalles de la orden</caption><thead><tr><th>Descripción</th><th>Cantidad</th><th>Precio unitario</th><th>Total</th></tr></thead><tbody>{order.lineas.map((line,index)=><tr key={index}><td>{line.descripcion}</td><td>{amount(line.cantidad,0)}</td><td>{amount(line.precio_unitario)}</td><td>{amount(line.total)}</td></tr>)}</tbody></table></div>{!order.lineas.length&&<p className="empty">La orden no tiene líneas.</p>}</section>
  </>:<>
   <OrderDirectoryFilters draft={draft} change={change} items={items} error={filterError}/>
   <div className="panel"><div className="table-scroll"><table><caption className="order-directory-sr">Órdenes de compra completadas</caption><thead><tr><th>Referencia</th><th>Fecha</th><th>Nodo</th><th>Proveedor</th><th>Moneda</th><th>Importe total</th><th>Estado</th></tr></thead><tbody>{rows.map(row=><tr key={row.id} className="order-directory-row" onClick={e=>openRow(e,row)}><td><a href={'#/'+base+'/'+row.id} onClick={e=>go(e,base+'/'+row.id)}>{row.numero||'Sin referencia'}</a></td><td>{date(row.fecha)}</td><td>{row.nodo||'—'}</td><td>{row.proveedor}</td><td>{row.moneda==='VES'?'Bs.':row.moneda}</td><td>{amount(row.total)}</td><td><span className={orderStateClass(row.estado)}>{orderState(row.estado)}</span></td></tr>)}</tbody></table></div>
   {!rows.length&&<p className="empty" role="status">{items.length?'No hay órdenes que coincidan con los filtros.':'No hay órdenes de compra completadas en esta empresa.'}</p>}
   <div className="pagination"><span role="status">{filtered.length} órdenes</span><div className="order-directory-pages"><button type="button" className="secondary" disabled={activePage===0} onClick={()=>setPage(x=>Math.max(0,x-1))}>Anterior</button><button type="button" className="secondary" disabled={activePage===maxPage} onClick={()=>setPage(x=>x+1)}>Siguiente</button></div></div></div>
  </>}
 </section>;
}
