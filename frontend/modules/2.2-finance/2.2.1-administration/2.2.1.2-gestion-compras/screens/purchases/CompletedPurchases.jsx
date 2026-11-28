import React,{useEffect,useState} from 'react';
import OrderDirectoryFilters from './OrderDirectoryFilters.jsx';
import {loadOrderDirectory,loadCompanyNodes,nodeOptions,matchesOrder,orderState,orderStateClass} from './purchaseOrders.mjs';
import {amount,date} from '../../../2.2.1.1-gestion-comercial/2.2.1.1.3-ventas/screens/list/salesFormat.mjs';
import './purchaseOrders.css';
// Compras: órdenes de compra en estado Completada, leídas de la base de datos (sin datos de demostración).
const API=window.location.origin==='https://finanzas-dev.uonify.com'?window.location.origin:'https://qx8nmypdhi.execute-api.us-west-1.amazonaws.com';
const endpoint=API+'/v1/administration/compras/ordenes',base='/modulos/finanzas/administracion/solicitudes-compra',orderBase='/modulos/finanzas/administracion/ordenes-compra';
const empty={from:'',to:'',currency:'',status:'',node:'',search:''};
const nodeErrors={401:'Tu sesión ha finalizado.',403:'No tienes permiso para consultar los nodos de esta empresa.'};
const errors={401:'Tu sesión ha finalizado. Vuelve a acceder.',403:'No tienes permiso para consultar compras.',404:'Las compras no están disponibles en esta empresa.',503:'No se pudieron consultar las compras. Puedes reintentar.'};
export default function CompletedPurchases({workspace,navigate}){
 const {tenant,company,context,request,denied}=workspace;
 const canRead=context.permissions.includes('administration.purchases.read'),canWrite=context.permissions.includes('administration.purchases.write');
 const [reload,setReload]=useState(0),[state,setState]=useState({scope:null,data:null,error:null}),[nodeState,setNodeState]=useState({scope:null,status:'loading',items:[],error:''}),[draft,setDraft]=useState(empty),[filters,setFilters]=useState(empty),[filterError,setFilterError]=useState(''),[page,setPage]=useState(0);
 const scope=JSON.stringify([tenant,company,reload,canRead]);
 useEffect(()=>{
  if(!canRead||!tenant||!company)return;
  let live=true;setState({scope,data:null,error:null});setDraft(empty);setFilters(empty);setFilterError('');setPage(0);
  loadOrderDirectory({request,endpoint,tenant,company,estado:'completada',isCurrent:()=>live}).then(data=>{if(live&&data!==null)setState({scope,data,error:null});}).catch(error=>{if(!live||error.name==='AbortError')return;setState({scope,data:null,error:errors[error.status]||'No se pudo completar la lectura de compras. No se muestran resultados parciales.'});if(error.status===403)denied();});
  return()=>{live=false;};
 },[scope]);
 useEffect(()=>{
  if(!canRead||!tenant||!company)return;
  let live=true;setNodeState({scope,status:'loading',items:[],error:''});
  loadCompanyNodes({request,apiBase:API,tenant,company,isCurrent:()=>live}).then(items=>{if(live&&items!==null)setNodeState({scope,status:'ready',items,error:''});}).catch(error=>{if(!live||error.name==='AbortError')return;setNodeState({scope,status:'error',items:[],error:nodeErrors[error.status]||'No se pudieron cargar los nodos. Puedes reintentar con Actualizar.'});});
  return()=>{live=false;};
 },[scope]);
 const current=state.scope===scope&&canRead?state:{data:null,error:null};
 if(!canRead)return <p className="notice error" role="alert">No tienes permiso para consultar compras.</p>;
 const change=(name,value)=>{const next={...draft,[name]:value};setDraft(next);if(next.from&&next.to&&next.to<next.from){setFilterError('La fecha hasta debe ser igual o posterior a la fecha desde.');return;}setFilterError('');setFilters(next);setPage(0);};
 const go=(event,url)=>{if(event.button!==0||event.ctrlKey||event.metaKey||event.shiftKey||event.altKey)return;event.preventDefault();navigate(url);};
 const openRow=(event,row)=>{if(event.button!==0||event.ctrlKey||event.metaKey||event.shiftKey||event.altKey||event.target.closest('a,button,input,select,textarea,[contenteditable=true]')||window.getSelection()?.toString())return;navigate(orderBase+'/'+row.id);};
 const items=Array.isArray(current.data)?current.data:[],nodeCurrent=nodeState.scope===scope?nodeState:{status:'loading',items:[],error:''},nodes={status:nodeCurrent.status,error:nodeCurrent.error,options:nodeCurrent.status==='ready'?nodeOptions(nodeCurrent.items,items):[]},filtered=items.filter(row=>matchesOrder(row,filters));
 const maxPage=Math.max(0,Math.ceil(filtered.length/10)-1),activePage=Math.min(page,maxPage),rows=filtered.slice(activePage*10,activePage*10+10);
 return <section className="purchase-orders-directory" aria-labelledby="completed-purchases-title">
  <p className="supplier-breadcrumb">Finanzas <span>/</span> Administración <span>/</span> Gestión de compras</p>
  <header className="page-heading"><div><h1 id="completed-purchases-title">Compras</h1><p>Órdenes de compra completadas de la empresa activa.</p></div><div className="actions"><button type="button" className="secondary" onClick={()=>setReload(x=>x+1)} disabled={!current.error&&current.data===null}>Actualizar</button>{canWrite&&<a className="order-directory-create" href="/?vista=solicitudes-compra&accion=crear" onClick={e=>go(e,base+'/nuevo')}>Crear compra</a>}</div></header>
  <p className="notice">Aquí aparecen las órdenes cuyo estado es Completada. Haz clic en una para ver su detalle y cambiar su estado.</p>
  {current.error?<div className="notice error" role="alert">{current.error}</div>:current.data===null?<p role="status">Cargando compras...</p>:<>
   <OrderDirectoryFilters draft={draft} change={change} items={items} error={filterError} nodes={nodes}/>
   <div className="panel"><div className="table-scroll"><table><caption className="order-directory-sr">Órdenes de compra completadas</caption><thead><tr><th>Referencia</th><th>Fecha</th><th>Nodo</th><th>Proveedor</th><th>Moneda</th><th>Importe total</th><th>Estado</th></tr></thead><tbody>{rows.map(row=><tr key={row.id} className="order-directory-row" onClick={e=>openRow(e,row)}><td><a href={'/?vista=ordenes-compra&id='+row.id} onClick={e=>go(e,orderBase+'/'+row.id)}>{row.numero||'Sin referencia'}</a></td><td>{date(row.fecha)}</td><td>{row.nodo||'—'}</td><td>{row.proveedor}</td><td>{row.moneda==='VES'?'Bs.':row.moneda}</td><td>{amount(row.total)}</td><td><span className={orderStateClass(row.estado)}>{orderState(row.estado)}</span></td></tr>)}</tbody></table></div>
   {!rows.length&&<p className="empty" role="status">{items.length?'No hay compras que coincidan con los filtros.':'No hay órdenes de compra completadas en esta empresa.'}</p>}
   <div className="pagination"><span role="status">{filtered.length} compras</span><div className="order-directory-pages"><button type="button" className="secondary" disabled={activePage===0} onClick={()=>setPage(x=>Math.max(0,x-1))}>Anterior</button><button type="button" className="secondary" disabled={activePage===maxPage} onClick={()=>setPage(x=>x+1)}>Siguiente</button></div></div></div>
  </>}
 </section>;
}
