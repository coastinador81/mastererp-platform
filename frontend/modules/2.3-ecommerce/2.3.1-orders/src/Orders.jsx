import React, { useCallback, useEffect, useRef, useState } from 'react';
import '../../../../shared/ui/design-tokens.css';
import './style.css';
import './directory.css';
import OrderDetail from './OrderDetail.jsx';
import FinanceIcon from '../../../2.2-finance/src/FinanceIcon.jsx';
import StatusBadge from '../../../../shared/status-badge/StatusBadge.jsx';
import LoadingState from '../../../../shared/loading-state/LoadingState.jsx';
import Toast from '../../../../shared/toast/Toast.jsx';
import EcommerceHelp from '../../src/EcommerceHelp.jsx';
import { NEXT, STATUS, dateTime, money, paymentMethodLabel, statusLabel } from './orderView.js';
import {closeDetail,detailFromHash,detailHref,openDetail} from '../../src/operationView.mjs';

async function call(runtime, path, options = {}) {
  const headers = { 'X-Tenant-Id': runtime.tenant, 'Content-Type': 'application/json', ...(options.headers || {}) };
  if (runtime.request) return runtime.request(runtime.api + path, { ...options, headers });
  const token = await window.mastererpAuth?.getAccessToken?.();
  if (!token) throw new Error('Sesión autenticada no disponible.');
  const response = await fetch(runtime.api + path, { ...options, headers: { ...headers, Authorization: `Bearer ${token}` } });
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(body.error?.message || `Error ${response.status}`);
  return body;
}

export default function Orders({ runtime, navigation }) {
  const requestedOrder = navigation ? navigation.orderId : detailFromHash('orders');
  const orderHref = orderId => navigation ? navigation.href(orderId) : detailHref('orders', orderId);
  const openOrder = orderId => navigation ? navigation.open(orderId) : openDetail('orders', orderId);
  const closeOrder = () => navigation ? navigation.close() : closeDetail('orders');
  function followOrder(event, orderId) {
    if (!navigation || event.defaultPrevented || event.button !== 0 ||
        event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    openOrder(orderId);
  }
  const [items, setItems] = useState([]), [status, setStatus] = useState(''), [query, setQuery] = useState('');
  const [selected, setSelected] = useState(null), [checked, setChecked] = useState([]), [bulkAction, setBulkAction] = useState(''), [ascending,setAscending]=useState(false),[loading, setLoading] = useState(true), [error, setError] = useState(''),[notice,setNotice]=useState(''), [nodes, setNodes] = useState({});
  const [moreFilters,setMoreFilters]=useState(false),[payment,setPayment]=useState(''),[nodeId,setNodeId]=useState(''),[dateFrom,setDateFrom]=useState(''),[dateTo,setDateTo]=useState(''),[cursor,setCursor]=useState(null),[previous,setPrevious]=useState([]),[nextCursor,setNextCursor]=useState(null);
  const writable = runtime.permissions?.includes('operations.orders.write') === true;
  const canCorrectAddress = runtime.permissions?.includes('operations.orders.address.correct') === true;
  const load = useCallback(async (activeCursor=cursor) => {
    setLoading(true); setError('');
    try { const canReadNodes=runtime.permissions?.includes('operations.nodes.read');
      const params=new URLSearchParams({limit:'10',sort:ascending?'oldest':'newest'});if(status)params.set('status',status);if(query.trim())params.set('q',query.trim());if(payment)params.set('payment',payment);if(nodeId)params.set('node_id',nodeId);if(dateFrom)params.set('date_from',dateFrom);if(dateTo)params.set('date_to',dateTo);if(activeCursor){params.set('after',activeCursor.after);params.set('after_id',activeCursor.after_id);}
      const [result,nodeRows]=await Promise.all([call(runtime, `/v1/companies/${runtime.company}/orders?${params}`),canReadNodes?call(runtime,`/v1/companies/${runtime.company}/nodes`).then(value=>value.items).catch(()=>[]):[]]);
      setItems(result.items);setNextCursor(result.next_cursor||null);setNodes(Object.fromEntries(nodeRows.map(node=>[node.id,node.name])));if(requestedOrder){const order=await call(runtime,`/v1/companies/${runtime.company}/orders/${encodeURIComponent(requestedOrder)}`);if(runtime.permissions?.includes('operations.returns.read'))order.returns=(await call(runtime,`/v1/companies/${runtime.company}/orders/${encodeURIComponent(requestedOrder)}/returns`)).items;setSelected(order);}else setSelected(null); }
    catch (problem) { setError(problem.message); } finally { setLoading(false); }
  }, [runtime,status,query,payment,nodeId,dateFrom,dateTo,ascending,cursor,requestedOrder]);
  useEffect(() => {if(!runtime.api||!runtime.tenant||!runtime.company)return;const timer=setTimeout(()=>{setCursor(null);setPrevious([]);setChecked([]);void load(null);},query.trim()?250:0);return()=>clearTimeout(timer);}, [runtime.api,runtime.tenant,runtime.company,status,query,payment,nodeId,dateFrom,dateTo,ascending,requestedOrder]);
  const pageItems=items;
  async function nextPage(){if(!nextCursor)return;setPrevious(value=>[...value,cursor]);setCursor(nextCursor);setChecked([]);await load(nextCursor);}
  async function previousPage(){if(!previous.length)return;const prior=previous.at(-1)||null;setPrevious(value=>value.slice(0,-1));setCursor(prior);setChecked([]);await load(prior);}
  const reviewKey=useRef(null);
  async function reviewPayment(detail) {
    const scope=JSON.stringify([selected.id,selected.version,detail.trim()]);
    if(reviewKey.current?.scope!==scope)reviewKey.current={scope,key:`payment-review:${crypto.randomUUID()}`};
    try {
      const updated=await call(runtime,`/v1/companies/${runtime.company}/orders/${selected.id}/transitions`,{
        method:'POST',headers:{'Idempotency-Key':reviewKey.current.key},
        body:JSON.stringify({version:selected.version,status:'CONFIRMED',reason:'PAYMENT_VALIDATED',payment_review:true,detail}),
      });
      setSelected(updated);setNotice('Ingreso comprobado y pedido confirmado.');reviewKey.current=null;await load();return true;
    }catch(problem){setError(problem.message);return false;}
  }
  async function transition(nextStatus, receipt) {
    if (!(NEXT[selected.status] || []).includes(nextStatus)) return;
    const reason = receipt ? 'FAILED_DELIVERY_RETURN_RECEIVED'
      : window.prompt(`Motivo para cambiar a ${statusLabel(nextStatus)}`, 'MANUAL_OPERATION');
    if (!reason) return false;
    const headers=receipt ? {'Idempotency-Key': receipt.key} : {};
    const changes=receipt ? {detail:receipt.detail,return_items:receipt.items} : {};
    try {
      const updated=await call(runtime, `/v1/companies/${runtime.company}/orders/${selected.id}/transitions`,
        {method:'POST',headers,body:JSON.stringify({version:selected.version,status:nextStatus,reason,...changes})});
      setSelected(updated);
      setNotice(receipt&&updated.status==='READY'?'Recepción registrada. Quedan unidades pendientes.':'Estado del pedido actualizado.');
      await load();
      return true;
    }
    catch (problem) { setError(problem.message); return false; }
  }
  async function addNote(note) {
    const key=`order-note-${crypto.randomUUID()}`;
    try { await call(runtime, `/v1/companies/${runtime.company}/orders/${selected.id}/notes`, {method:'POST',headers:{'Idempotency-Key':key},body:JSON.stringify({note})}); setSelected(await call(runtime,`/v1/companies/${runtime.company}/orders/${selected.id}`));setNotice('Nota interna registrada.'); return true; }
    catch (problem) { setError(problem.message); return false; }
  }
  async function correctAddress(correction) {
    try { setSelected(await call(runtime, `/v1/companies/${runtime.company}/orders/${selected.id}/address-corrections`, {method:'POST',body:JSON.stringify({version:selected.version,...correction})}));setNotice('Dirección del pedido corregida.'); await load(); return true; }
    catch (problem) { setError(problem.message); return false; }
  }
  async function completePickup(evidence) {
    try { setSelected(await call(runtime, `/v1/companies/${runtime.company}/orders/${selected.id}/pickup-completion`, {method:'POST',body:JSON.stringify({version:selected.version,...evidence})}));setNotice('Retiro registrado. El pedido fue entregado sin generar una ruta.');await load();return true; }
    catch (problem) { setError(problem.message); return false; }
  }
  async function returnCommand(path,payload,key,success){
    try{await call(runtime,`/v1/companies/${runtime.company}/orders/${selected.id}/returns${path}`,{method:'POST',headers:key?{'Idempotency-Key':key}:{},body:JSON.stringify(payload)});const order=await call(runtime,`/v1/companies/${runtime.company}/orders/${selected.id}`);order.returns=(await call(runtime,`/v1/companies/${runtime.company}/orders/${selected.id}/returns`)).items;setSelected(order);setNotice(success);return true;}catch(problem){setError(problem.message);return false;}
  }
  const requestReturn=payload=>returnCommand('',payload,`order-return-${crypto.randomUUID()}`,'Solicitud de devolución registrada.');
  const decideReturn=(record,payload)=>returnCommand(`/${record.id}/decision`,payload,null,payload.decision==='AUTHORIZED'?'Devolución autorizada.':'Devolución rechazada.');
  const receiveReturn=(record,payload)=>returnCommand(`/${record.id}/receipt`,payload,null,'Recepción e inventario registrados.');
  async function applyBulk(){
    const orders=items.filter(order=>checked.includes(order.id)&&(NEXT[order.status]||[]).includes(bulkAction)&&(bulkAction!=='CONFIRMED'||['VALIDATED','PENDING_COLLECTION'].includes(order.payment_snapshot?.status)));
    if(!bulkAction||!orders.length)return;
    if(orders.length!==checked.length){setError('La acción no es válida para todos los pedidos seleccionados. Filtra por estado e inténtalo nuevamente.');return;}
    const reason=window.prompt(`Motivo para cambiar ${orders.length} pedidos a ${statusLabel(bulkAction)}`,'OPERACION_AGRUPADA');if(!reason)return;
    try{await call(runtime,`/v1/companies/${runtime.company}/orders/bulk-transitions`,{method:'POST',body:JSON.stringify({orders:orders.map(order=>({id:order.id,version:order.version})),status:bulkAction,reason})});setChecked([]);setBulkAction('');setNotice('Pedidos actualizados correctamente.');await load();}
    catch(problem){setError(problem.message);}
  }
  return <section className="canonical-module orders-module supplier-directory orders-directory">
    <div className="page-heading"><div><nav className="supplier-breadcrumb" aria-label="Ruta de navegación"><span>E-commerce</span><span>/</span><span className="current">Operaciones</span></nav><h1>Pedidos</h1><p className="supplier-subtitle">Consulta y gestiona el ciclo operativo de cada pedido.</p></div><div className="payment-page-actions">{!selected&&!requestedOrder&&<EcommerceHelp runtime={runtime} tourKey="orders" version={2} steps={[
      {target:'.orders-filters',title:'Busca y filtra pedidos',text:'Busca por número, cliente o correo. Abre Más filtros para elegir fechas, método de pago o nodo.'},
      {target:'.orders-directory-table .sort-button',title:'Ordena por fecha',text:'Cambia entre los pedidos más recientes y los más antiguos.'},
      ...(writable?[{target:'.orders-bulk',title:'Gestiona varios pedidos',text:'Selecciona los pedidos, elige Confirmar o Cancelar y pulsa Aplicar. Revisa el estado y el pago de cada pedido antes del cambio.'}]:[]),
      {target:'.orders-module .page-heading button:last-child',title:'Sincroniza el listado',text:'Vuelve a consultar los pedidos con los filtros actuales.'},
      {target:'.orders-directory-table',title:'Consulta el detalle',text:writable?'Abre el pedido para revisar el historial y ejecutar las acciones permitidas para su etapa.':'Abre el pedido para consultar su estado, entrega e historial.'}
    ]}/>}<button onClick={()=>{runtime.invalidateReads?.();void load(cursor);}} disabled={loading}>{loading ? 'Sincronizando…' : 'Sincronizar pedidos'}</button></div></div>
    <Toast message={error} tone="error" onClose={()=>setError('')}/><Toast message={!error&&notice} tone="success" onClose={()=>setNotice('')}/>
    {selected ? <OrderDetail runtime={runtime} order={selected} companyProfile={runtime.companyProfile} writable={writable} reviewPayment={reviewPayment} transition={transition} addNote={addNote} correctAddress={correctAddress} completePickup={completePickup} canCorrectAddress={canCorrectAddress} requestReturn={requestReturn} decideReturn={decideReturn} receiveReturn={receiveReturn} permissions={runtime.permissions||[]} nodes={nodes} close={closeOrder} nodeName={selected.node_name||nodes[selected.branch_id]} canOpenCustomer={runtime.permissions?.includes('administration.parties.read')} /> : loading && requestedOrder ? <LoadingState label="Cargando pedido…"/> : navigation && requestedOrder ? (
      <button type="button" onClick={closeOrder}>Volver al listado</button>
    ) : <>
      <div className="panel supplier-directory-panel"><div className="orders-list-title"><div><h2>Todos los pedidos <span>{items.length}</span></h2><small>Información operativa actual</small></div></div><div className="orders-filters"><label className="supplier-search"><FinanceIcon name="search"/><input type="search" aria-label="Buscar pedidos" value={query} onChange={event => setQuery(event.target.value)} placeholder="Buscar por pedido, cliente o correo…" /></label><label className="orders-status-filter"><span className="sr-only">Estado</span><select value={status} onChange={event => setStatus(event.target.value)}><option value="">Todos</option>{Object.entries(STATUS).map(([value, item]) => <option key={value} value={value}>{item.label}</option>)}</select></label><button className="secondary" onClick={()=>setMoreFilters(value=>!value)} aria-expanded={moreFilters}>Más filtros</button></div>{moreFilters?<div className="orders-advanced"><label>Desde<input type="date" value={dateFrom} onChange={event=>setDateFrom(event.target.value)}/></label><label>Hasta<input type="date" value={dateTo} onChange={event=>setDateTo(event.target.value)}/></label><label>Método de pago<select value={payment} onChange={event=>setPayment(event.target.value)}><option value="">Todos</option><option value="cash">Efectivo</option><option value="mobile_payment">Pago móvil</option><option value="card">Tarjeta</option><option value="transfer">Transferencia</option></select></label><label>Nodo<select value={nodeId} onChange={event=>setNodeId(event.target.value)}><option value="">Todos los nodos</option>{Object.entries(nodes).map(([id,name])=><option key={id} value={id}>{name}</option>)}</select></label></div>:null}{writable && <div className="orders-bulk"><span>{checked.length} seleccionados</span><select aria-label="Acción agrupada" value={bulkAction} onChange={event=>setBulkAction(event.target.value)}><option value="">Acciones agrupadas</option><option value="CONFIRMED">Confirmar</option><option value="CANCELLED">Cancelar</option></select><button className="secondary" disabled={!checked.length||!bulkAction} onClick={applyBulk}>Aplicar</button></div>}
        <div className="table-scroll"><table className="suppliers-table orders-directory-table prestashop-orders-table"><thead><tr>{writable && <th><input type="checkbox" aria-label="Seleccionar todos" checked={pageItems.length>0&&pageItems.every(order=>checked.includes(order.id))} onChange={event=>setChecked(event.target.checked?[...new Set([...checked,...pageItems.map(order=>order.id)])]:checked.filter(id=>!pageItems.some(order=>order.id===id)))}/></th>}<th>Pedido</th><th>Cliente</th><th>Productos</th><th>Nodo</th><th>Pago</th><th>Total</th><th>Estado</th><th><button className="sort-button" onClick={()=>setAscending(!ascending)}>Fecha {ascending?'↑':'↓'}</button></th><th><span className="sr-only">Ver</span></th></tr></thead><tbody>{pageItems.map(order => <tr key={order.id} className="order-clickable-row" onClick={event=>{if(!event.target.closest('a,button,input,label,select'))openOrder(order.id);}}>{writable && <td><input type="checkbox" aria-label={`Seleccionar pedido ${order.number}`} checked={checked.includes(order.id)} onChange={event=>setChecked(current=>event.target.checked?[...new Set([...current,order.id])]:current.filter(id=>id!==order.id))}/></td>}<td><a className="order-number-link" href={orderHref(order.id)} onClick={event=>followOrder(event,order.id)}>{order.number}</a></td><td><span className="customer-cell"><i>{(order.customer_snapshot?.name||'C').split(/\s+/).slice(0,2).map(part=>part[0]).join('').toUpperCase()}</i><span><strong>{order.customer_snapshot?.name || 'Cliente del pedido'}</strong><small>{order.customer_snapshot?.email || order.customer_snapshot?.phone || 'Sin contacto'}</small></span></span></td><td>{order.items.reduce((sum,item)=>sum+Number(item.quantity||0),0)} productos</td><td>{order.node_name||nodes[order.branch_id]||'Nodo no disponible'}</td><td>{paymentMethodLabel(order.payment_snapshot?.method,order.payment_snapshot)}</td><td><strong>{money(order.total, order.currency)}</strong></td><td><StatusBadge status={order.status}>{statusLabel(order.status)}</StatusBadge></td><td>{dateTime(order.created_at)}</td><td><a className="row-chevron" href={orderHref(order.id)} onClick={event=>followOrder(event,order.id)} aria-label={`Ver detalle del pedido ${order.number}`}>›</a></td></tr>)}</tbody></table></div>
        {loading ? <LoadingState label="Cargando pedidos…"/> : !items.length ? <p className="table-message">No hay pedidos para este filtro.</p> : <footer className="orders-footer"><span>Mostrando {pageItems.length} pedidos</span><div><button disabled={!previous.length} onClick={()=>void previousPage()}>Anterior</button><b>{previous.length+1}</b><button disabled={!nextCursor} onClick={()=>void nextPage()}>Siguiente</button></div></footer>}
      </div>
    </>}
  </section>;
}
