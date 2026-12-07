import React,{useEffect,useState} from 'react';
import Purchases from './Purchases.jsx';
import OrderInvoiceObjects from './OrderInvoiceObjects.jsx';
import OrderDirectoryFilters from './OrderDirectoryFilters.jsx';
import {loadOrderDirectory,readOrder,loadCompanyNodes,nodeOptions,matchesOrder,orderState,orderStateClass,updateOrderState,ORDER_STATES} from './purchaseOrders.mjs';
import {amount,date} from '../../../2.2.1.1-gestion-comercial/2.2.1.1.3-ventas/screens/list/salesFormat.mjs';
import './purchaseOrders.css';
const API=window.location.origin==='https://finanzas-dev.uonify.com'?window.location.origin:'https://qx8nmypdhi.execute-api.us-west-1.amazonaws.com';
const endpoint=API+'/v1/administration/compras/ordenes',base='/modulos/finanzas/administracion/ordenes-compra';
const empty={from:'',to:'',currency:'',status:'',node:'',search:''};
const nodeErrors={401:'Tu sesión ha finalizado.',403:'No tienes permiso para consultar los nodos de esta empresa.'};
const statusErrors={400:'El estado elegido no es válido.',401:'Tu sesión ha finalizado. Vuelve a acceder.',403:'No tienes permiso para cambiar el estado de esta orden.',404:'El cambio de estado aún no está disponible en este entorno o la orden no existe.',409:'La orden cambió mientras guardabas. Recarga e inténtalo de nuevo.',503:'No se pudo guardar el estado. Puedes reintentar.'};
const errors={401:'Tu sesión ha finalizado. Vuelve a acceder.',403:'No tienes permiso para consultar estas órdenes.',404:'La orden no está disponible en esta empresa.',503:'No se pudieron consultar las ordenes. Puedes reintentar.'};
export default function PurchaseOrders({workspace,path,navigate}){
 const {tenant,company,context,request,denied}=workspace;
 const tail=path.slice(base.length).split('/').filter(Boolean),form=tail[0]==='nuevo'||tail[1]==='editar',id=tail[0]&&tail[0]!=='nuevo'?tail[0]:null;
 const canRead=context.permissions.includes('administration.purchases.read'),canWrite=context.permissions.includes('administration.purchases.write');
 // TEMP: todos los usuarios pueden cambiar estado. El selector y Guardar ya no exigen purchases.write; Editar borrador sí.
 const [reload,setReload]=useState(0),[state,setState]=useState({scope:null,data:null,error:null}),[nodeState,setNodeState]=useState({scope:null,status:'loading',items:[],error:''}),[draft,setDraft]=useState(empty),[filters,setFilters]=useState(empty),[filterError,setFilterError]=useState(''),[page,setPage]=useState(0);
 const scope=JSON.stringify([tenant,company,id,reload,canRead]);
 useEffect(()=>{
  if(form||!canRead||!tenant||!company)return;
  let live=true;setState({scope,data:null,error:null});setDraft(empty);setFilters(empty);setFilterError('');setPage(0);
  const load=id?readOrder:loadOrderDirectory;
  load({request,endpoint,tenant,company,id,isCurrent:()=>live}).then(data=>{if(live&&data!==null)setState({scope,data,error:null});}).catch(error=>{if(!live||error.name==='AbortError')return;setState({scope,data:null,error:errors[error.status]||'No se pudo completar la lectura de órdenes. No se muestran resultados parciales.'});if(error.status===403)denied();});
  return()=>{live=false;};
 },[scope,form]);
 useEffect(()=>{
  if(form||id||!canRead||!tenant||!company)return;
  let live=true;setNodeState({scope,status:'loading',items:[],error:''});
  loadCompanyNodes({request,apiBase:API,tenant,company,isCurrent:()=>live}).then(items=>{if(live&&items!==null)setNodeState({scope,status:'ready',items,error:''});}).catch(error=>{if(!live||error.name==='AbortError')return;setNodeState({scope,status:'error',items:[],error:nodeErrors[error.status]||'No se pudieron cargar los nodos. Puedes reintentar con Actualizar.'});});
  return()=>{live=false;};
 },[scope,form,id]);
 const [status,setStatus]=useState({value:'',busy:false,error:'',saved:''});
 const loadedOrder=id&&state.scope===scope&&state.data&&!Array.isArray(state.data)?state.data:null;
 useEffect(()=>{if(loadedOrder)setStatus(current=>({...current,value:loadedOrder.estado,busy:false,error:''}));},[loadedOrder?.id,loadedOrder?.estado]);
 useEffect(()=>{setStatus({value:'',busy:false,error:'',saved:''});},[id]);
 const current=state.scope===scope&&canRead?state:{data:null,error:null};
 if(form)return <Purchases workspace={workspace} capacity="ordenes-compra" path={path} navigate={navigate}/>;
 if(!canRead)return <p className="notice error" role="alert">No tienes permiso para consultar órdenes de compra.</p>;
 const change=(name,value)=>{const next={...draft,[name]:value};setDraft(next);if(next.from&&next.to&&next.to<next.from){setFilterError('La fecha hasta debe ser igual o posterior a la fecha desde.');return;}setFilterError('');setFilters(next);setPage(0);};
 const go=(event,url)=>{if(event.button!==0||event.ctrlKey||event.metaKey||event.shiftKey||event.altKey)return;event.preventDefault();navigate(url);};
 const openRow=(event,row)=>{if(event.button!==0||event.ctrlKey||event.metaKey||event.shiftKey||event.altKey||event.target.closest('a,button,input,select,textarea,[contenteditable=true]')||window.getSelection()?.toString())return;navigate(base+'/'+row.id);};
 const saveStatus=async event=>{
  event.preventDefault();
  if(!canRead||status.busy||!order||status.value===order.estado)return;
  const target=scope;setStatus(s=>({...s,busy:true,error:'',saved:''}));
  try{
   const updated=await updateOrderState({request,endpoint,tenant,company,id,estado:status.value});
   setState(st=>st.scope===target?{...st,data:{...st.data,...updated}}:st);
   setStatus({value:updated.estado,busy:false,error:'',saved:'Estado guardado: '+orderState(updated.estado)+'.'});
  }catch(error){
   if(error.status===403)denied();
   setStatus(s=>({...s,busy:false,error:statusErrors[error.status]||'No se pudo guardar el estado. Puedes reintentar.'}));
  }
 };
 const items=!id&&Array.isArray(current.data)?current.data:[],nodeCurrent=nodeState.scope===scope?nodeState:{status:'loading',items:[],error:''},nodes={status:nodeCurrent.status,error:nodeCurrent.error,options:nodeCurrent.status==='ready'?nodeOptions(nodeCurrent.items,items):[]},filtered=items.filter(row=>matchesOrder(row,filters));
 const maxPage=Math.max(0,Math.ceil(filtered.length/10)-1),activePage=Math.min(page,maxPage),rows=filtered.slice(activePage*10,activePage*10+10),order=id?current.data:null;
 return <section className="purchase-orders-directory" aria-labelledby="order-directory-title">
  <p className="supplier-breadcrumb">Finanzas <span>/</span> Administración <span>/</span> Gestión de compras</p>
  <header className="page-heading"><div>{id&&<a href="/?vista=ordenes-compra" onClick={e=>go(e,base)}>Volver a órdenes</a>}<h1 id="order-directory-title">{id?(order?.numero||'Detalle de la orden'):'Órdenes de compra'}</h1><p>Consulta las órdenes registradas de la empresa activa.</p></div><div className="actions"><button type="button" className="secondary" onClick={()=>setReload(x=>x+1)} disabled={!current.error&&current.data===null}>Actualizar</button>{!id&&canWrite&&<a className="order-directory-create" href="/?vista=ordenes-compra&accion=crear" onClick={e=>go(e,base+'/nuevo')}>Crear orden</a>}</div></header>
  <p className="notice">{id?'La orden se completa al cerrar su recepción desde Inventario. El cambio manual de estado no registra existencias ni actualiza costos.':'Haz clic en una orden para ver su detalle y actualizar su estado.'}</p>
  {current.error?<div className="notice error" role="alert">{current.error}</div>:current.data===null?<p role="status">Cargando órdenes de compra...</p>:id&&order?<>
   <section className="panel"><h2>Información general</h2><dl className="order-directory-detail">{[['Referencia',order.numero||'Sin referencia'],['Proveedor',order.proveedor],['Fecha',date(order.fecha)],['Estado',<span className={orderStateClass(order.estado)}>{orderState(order.estado)}</span>],['Moneda',order.moneda],['Total',amount(order.total)],['Total en moneda base',order.moneda_base+' '+amount(order.total_base)],['Tipo de cambio',order.tipo_cambio],['Fecha y fuente del cambio',date(order.cambio_fecha)+' / '+order.cambio_fuente],['Versión',order.version]].map(([name,value])=><div key={name}><dt>{name}</dt><dd>{value}</dd></div>)}</dl>{order.origen_id&&<a href={'/?vista=solicitudes-compra&id='+order.origen_id+'&datos=reales'}>Consultar compra de origen</a>}</section>
   <section className="panel order-state-panel" aria-labelledby="order-state-title"><h2 id="order-state-title">Estado de la orden</h2>
    {order.estado==='completada'?<p className="notice">Esta orden figura como completada. La finalización con actualización de stock y costo se realiza desde Inventario al cerrar el conteo y adjuntar la factura.</p>:<form className="order-state-form" onSubmit={saveStatus}>
     <label>Nuevo estado<select aria-label="Nuevo estado" value={status.value||order.estado} disabled={status.busy} onChange={e=>setStatus({value:e.target.value,busy:false,error:'',saved:''})}>{!ORDER_STATES.some(([value])=>value===order.estado)&&<option value={order.estado}>{orderState(order.estado)}</option>}{ORDER_STATES.filter(([value])=>value!=='completada').map(([value,label])=><option key={value} value={value}>{label}</option>)}</select></label>
     <button type="submit" disabled={status.busy||(status.value||order.estado)===order.estado||(status.value||order.estado)==='completada'}>{status.busy?'Guardando…':'Guardar'}</button>
     <p className="order-state-current">Estado actual <span className={orderStateClass(order.estado)}>{orderState(order.estado)}</span>{order.estado_manual?' · fijado manualmente':''}</p>
    </form>}
    {status.error&&<p className="notice error" role="alert">{status.error}</p>}
    {status.saved&&<p className="notice order-state-saved" role="status">{status.saved}</p>}
   </section>
   <section className="panel"><h2>Productos y servicios</h2><div className="table-scroll"><table><caption className="order-directory-sr">Detalles de la orden</caption><thead><tr><th>Descripción</th><th>Cantidad</th><th>Precio unitario</th><th>Total</th></tr></thead><tbody>{order.lineas.map((line,index)=><tr key={index}><td>{line.descripcion}</td><td>{amount(line.cantidad,0)}</td><td>{amount(line.precio_unitario)}</td><td>{amount(line.total)}</td></tr>)}</tbody></table></div></section>
   <OrderInvoiceObjects key={tenant+company+id} workspace={workspace} orderId={id} order={order} navigate={navigate}/>
   {canWrite&&order.editable&&<a href={'/?vista=ordenes-compra&id='+id+'&accion=editar'} onClick={e=>go(e,base+'/'+id+'/editar')}>Editar borrador</a>}
  </>:<>
   <OrderDirectoryFilters draft={draft} change={change} items={items} error={filterError} nodes={nodes}/>
   <div className="panel"><div className="table-scroll"><table><caption className="order-directory-sr">Órdenes de compra registradas</caption><thead><tr><th>Referencia</th><th>Fecha</th><th>Nodo</th><th>Proveedor</th><th>Moneda</th><th>Importe total</th><th>Estado</th></tr></thead><tbody>{rows.map(row=><tr key={row.id} className="order-directory-row" onClick={e=>openRow(e,row)}><td><a href={'/?vista=ordenes-compra&id='+row.id} onClick={e=>go(e,base+'/'+row.id)}>{row.numero||'Sin referencia'}</a></td><td>{date(row.fecha)}</td><td>{row.nodo||'—'}</td><td>{row.proveedor}</td><td>{row.moneda==='VES'?'Bs.':row.moneda}</td><td>{amount(row.total)}</td><td><span className={orderStateClass(row.estado)}>{orderState(row.estado)}</span></td></tr>)}</tbody></table></div>
   {!rows.length&&<p className="empty" role="status">{items.length?'No hay órdenes que coincidan con los filtros.':'No hay órdenes registradas en esta empresa.'}</p>}
   <div className="pagination"><span role="status">{filtered.length} órdenes</span><div className="order-directory-pages"><button type="button" className="secondary" disabled={activePage===0} onClick={()=>setPage(x=>Math.max(0,x-1))}>Anterior</button><button type="button" className="secondary" disabled={activePage===maxPage} onClick={()=>setPage(x=>x+1)}>Siguiente</button></div></div></div>
  </>}
 </section>;
}
