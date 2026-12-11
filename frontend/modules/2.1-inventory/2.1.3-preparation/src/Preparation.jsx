import React,{useCallback,useEffect,useMemo,useState}from'react';
import'./style.css';
import{DetailBackLink,DetailLink,useCommerceHref}from'../../../../app-shell/src/CommerceDetailLinks.jsx';
import{detailHref}from'../../../../app-shell/src/detailRoutes.mjs';
import{detailFromHash}from'../../../2.3-ecommerce/src/operationView.mjs';
import{money}from'../../../2.3-ecommerce/2.3.1-orders/src/orderView.js';
import StatusBadge from'../../../../shared/status-badge/StatusBadge.jsx';
import LoadingState from'../../../../shared/loading-state/LoadingState.jsx';
import{QUEUE_STATUSES,buildQueue,canComplete,isPickup,progressOf,readyStep,stageLabelFor}from'./preparationQueue.mjs';
import Toast from'../../../../shared/toast/Toast.jsx';
import ActionDialog from'../../../../shared/dialog/ActionDialog.jsx';
import{collectCursorPages,collectOffsetPages}from'../../../2.3-ecommerce/src/operationPages.mjs';

const call=(runtime,path,options={})=>runtime.request(runtime.api+path,{...options,headers:{'X-Tenant-Id':runtime.tenant,'Content-Type':'application/json',...(options.headers||{})}});
const customerName=order=>order.customer_snapshot?.name||'Cliente del pedido';
const day=value=>new Intl.DateTimeFormat('es-VE',{dateStyle:'medium'}).format(new Date(value));

function QueueRow({entry,index}){
  const progress=progressOf(entry),[label,tone]=stageLabelFor(entry);
  const action=entry.stage==='NOT_STARTED'?'Iniciar':entry.stage==='READY'?'Ver detalle':'Preparar';
  return <div className="preparation-row"><span className="queue-number">{index+1}</span><span><strong>{entry.order.number}</strong><small>{customerName(entry.order)} · {day(entry.order.created_at)}</small></span><span><strong>{entry.items.length}</strong><small>{entry.items.length===1?'producto':'productos'}</small></span><StatusBadge tone={tone}>{label}</StatusBadge><span className="preparation-progress"><i><b style={{width:`${progress}%`}}/></i><small>{progress}%</small></span><DetailLink route="preparation" id={entry.order.id} label={action}/></div>;
}

function NextStep({entry,write,busy,start,complete}){
  const hrefFor=useCommerceHref();
  if(entry.stage==='READY'){
    const step=readyStep(entry),href=hrefFor(step.route,step.detail?entry.order.id:undefined);
    return <section className="ops-detail-card preparation-summary"><header><h2>{step.title}</h2></header><p>{step.description}</p>{step.route?<a className="primary" href={href}>{step.label}</a>:null}</section>;
  }
  if(!write)return null;
  if(entry.stage==='NOT_STARTED')return <section className="ops-detail-card preparation-summary"><header><h2>Siguiente paso</h2></header><p>{entry.order.status==='PREPARING'?'Este pedido se marcó en preparación sin lista de productos. Inícialo para crearla.':'Inicia la preparación para marcar los productos.'}</p><button className="primary" disabled={busy} onClick={start}>{busy?'Iniciando…':'Iniciar preparación'}</button></section>;
  return null;
}

function CompletionStep({entry,write,busy,complete}){
  if(!write||entry.stage!=='IN_PROGRESS')return null;
  const pending=entry.items.filter(item=>item.status!=='DONE').length,ready=canComplete(entry);
  return <footer className={`preparation-completion ${ready?'ready':''}`}><div><small>PASO 2</small><strong>{ready?'Productos confirmados':'Finaliza la preparación'}</strong><p>{ready?(isPickup(entry)?'Ya puedes dejar el pedido listo para retirar.':'Ya puedes dejar el pedido listo para despacho.'):`Falta confirmar ${pending} ${pending===1?'producto':'productos'} en la lista.`}</p></div><button className="primary" disabled={busy||!ready} onClick={complete}>{busy?'Guardando…':'Finalizar preparación'}</button></footer>;
}

export default function Preparation({runtime,recordId}){
  const[entries,setEntries]=useState([]),[loading,setLoading]=useState(true),[busy,setBusy]=useState(false),[error,setError]=useState(''),[notice,setNotice]=useState(''),[view,setView]=useState('list'),[nodes,setNodes]=useState({}),[query,setQuery]=useState(''),[page,setPage]=useState(0),[dialog,setDialog]=useState(null);
  const requested=recordId ?? detailFromHash('preparation'),write=runtime.permissions.includes('operations.preparation.write');
  const load=useCallback(async()=>{setLoading(true);try{
    const base=`/v1/companies/${runtime.company}`;
    const[orderLists,preparations,nodeRows]=await Promise.all([
      Promise.all(QUEUE_STATUSES.map(status=>collectCursorPages((cursor,limit)=>call(runtime,`${base}/orders?status=${status}&limit=${limit}${cursor?`&cursor=${encodeURIComponent(cursor)}`:''}`)))),
      collectOffsetPages((offset,limit)=>call(runtime,`${base}/preparations?status=IN_PROGRESS&limit=${limit}&offset=${offset}`)),
      runtime.permissions.includes('operations.nodes.read')?call(runtime,`${base}/nodes`).then(value=>value.items).catch(()=>[]):[]]);
    setEntries(buildQueue(orderLists.flat(),preparations));setNodes(Object.fromEntries(nodeRows.map(node=>[node.id,node.name])));setError('');
  }catch(problem){setError(problem.message);}finally{setLoading(false)}},[runtime]);
  useEffect(()=>{if(runtime.company)void load();},[runtime.company,load]);
  const selected=useMemo(()=>entries.find(entry=>entry.order.id===requested)||null,[entries,requested]);
  const metrics=useMemo(()=>({pending:entries.filter(entry=>entry.stage!=='READY').length,products:entries.reduce((sum,entry)=>sum+(entry.stage==='READY'?0:entry.items.filter(item=>item.status!=='DONE').length),0),ready:entries.filter(entry=>entry.stage==='READY').length}),[entries]);
  async function act(path,body,success){setBusy(true);try{await call(runtime,`/v1/companies/${runtime.company}/orders/${selected.order.id}/preparation${path}`,{method:path.startsWith('/items')?'PATCH':'POST',body:JSON.stringify(body)});setDialog(null);setNotice(success||'Preparación actualizada.');await load();}catch(problem){setError(problem.message);}finally{setBusy(false)}}
  const start=()=>act('/start',{node_id:selected.order.branch_id,order_version:selected.order.version});
  const complete=()=>setDialog({type:'complete'});
  function mark(item){if(item.status==='DONE')setDialog({type:'reopen',item});else void act(`/items/${item.line_id}`,{version:item.version,status:'DONE',reason:null},'Producto confirmado.');}
  const normalized=query.trim().toLocaleLowerCase('es-VE'),filtered=entries.filter(entry=>!normalized||`${entry.order.number} ${customerName(entry.order)}`.toLocaleLowerCase('es-VE').includes(normalized)),pageSize=20,pages=Math.max(1,Math.ceil(filtered.length/pageSize)),visible=filtered.slice(page*pageSize,(page+1)*pageSize);
  if(requested&&!selected)return <section className="canonical-module preparation-module operation-directory">{loading?<LoadingState label="Cargando pedido…"/>:<><DetailBackLink route="preparation" label="preparación"/><p className="table-message">Este pedido no está en la cola de preparación.</p><a className="secondary" href={runtime.orderHref?.(requested) ?? detailHref('orders',requested)}>Ver pedido</a></>}</section>;
  return <section className="canonical-module preparation-module operation-directory"><Toast message={error} tone="error" onClose={()=>setError('')}/><Toast message={!error&&notice} tone="success" onClose={()=>setNotice('')}/><ActionDialog open={dialog?.type==='complete'} title="Finalizar preparación" description={`El pedido ${selected?.order.number||''} quedará listo para ${isPickup(selected)?'retirar':'despacho'}.`} confirmLabel="Finalizar preparación" busy={busy} onCancel={()=>setDialog(null)} onConfirm={()=>void act('/complete',{version:selected.preparation.version},'Preparación finalizada.')}/><ActionDialog open={dialog?.type==='reopen'} title="Volver producto a pendiente" description="El cambio quedará registrado en la preparación." reasonLabel="Motivo" reasonRequired busy={busy} onCancel={()=>setDialog(null)} onConfirm={reason=>void act(`/items/${dialog.item.line_id}`,{version:dialog.item.version,status:'PENDING',reason},'Producto devuelto a pendiente.')}/><div className="page-heading"><div><nav className="supplier-breadcrumb"><span>E-commerce</span><span>/</span><span className="current">Operaciones</span></nav><h1>Preparación</h1><p className="supplier-subtitle">Organiza los productos y déjalos listos para despacho o retiro.</p></div><button disabled={loading} onClick={()=>{runtime.invalidateReads?.();void load();}}>{loading?'Actualizando…':'Actualizar'}</button></div>
    {!selected?<><div className="preparation-metrics"><article><strong>{metrics.pending}</strong><span>Por preparar</span></article><article><strong>{metrics.products}</strong><span>Productos pendientes</span></article><article><strong>{metrics.ready}</strong><span>Listos para despacho</span></article></div><div className="panel preparation-queue"><header><div><h2>Cola de preparación</h2><p>{filtered.length} pedidos encontrados</p></div><div className="view-toggle"><button className={view==='list'?'active':''} onClick={()=>setView('list')}>Lista</button><button className={view==='board'?'active':''} onClick={()=>setView('board')}>Tablero</button></div></header><label className="supplier-search"><span className="sr-only">Buscar preparación</span><input type="search" value={query} placeholder="Buscar pedido o cliente" onChange={event=>{setQuery(event.target.value);setPage(0);}}/></label>{loading&&!entries.length?<LoadingState label="Cargando cola de preparación…"/>:null}<div className={`preparation-items ${view}`}>{visible.map((entry,index)=><QueueRow key={entry.order.id} entry={entry} index={page*pageSize+index}/>)}</div>{!loading&&!filtered.length?<p className="table-message">No hay pedidos que coincidan con la búsqueda.</p>:null}<div className="operation-pagination"><span>Página {page+1} de {pages}</span><button className="secondary" disabled={page===0} onClick={()=>setPage(value=>value-1)}>Anterior</button><button className="secondary" disabled={page+1>=pages} onClick={()=>setPage(value=>value+1)}>Siguiente</button></div></div></>:
      <div className="preparation-detail"><DetailBackLink route="preparation" label="preparación"/><div className="detail-title"><div><nav>E-commerce / Operaciones / Preparación</nav><h1>Preparar pedido {selected.order.number}</h1><p>{customerName(selected.order)}</p></div><StatusBadge tone={stageLabelFor(selected)[1]}>{stageLabelFor(selected)[0]}</StatusBadge></div><div className="preparation-detail-progress"><span><small>Progreso de preparación</small><strong>{selected.items.filter(item=>item.status==='DONE').length} de {selected.items.length} productos listos</strong></span><b>{progressOf(selected)}%</b><i><span style={{width:`${progressOf(selected)}%`}}/></i></div><div className="preparation-detail-grid"><section className="ops-detail-card"><header><div><h2>{selected.stage==='IN_PROGRESS'?'1. Confirma los productos':'Productos del pedido'}</h2><p>{selected.stage==='NOT_STARTED'?'Inicia la preparación para confirmar los productos.':'Verifica cantidad y producto antes de confirmarlo como listo.'}</p></div><strong>{selected.items.filter(item=>item.status==='DONE').length}/{selected.items.length}</strong></header><div className="preparation-checklist">{selected.items.map(item=><article key={item.line_id}><span className={`check ${item.status==='DONE'||selected.stage==='READY'?'done':''}`}>{item.status==='DONE'||selected.stage==='READY'?'✓':'○'}</span><span><strong>{item.line?.product_name||'Producto'}</strong><small>SKU: {item.line?.product_code||'—'} · Cantidad: {item.line?.quantity||0}</small></span><span><small>{money(item.line?.unit_price||0,selected.order.currency)}</small><b>{money(item.line?.subtotal||0,selected.order.currency)}</b></span>{write&&selected.stage==='IN_PROGRESS'?<button className="secondary" disabled={busy} onClick={()=>mark(item)}>{item.status==='DONE'?'Deshacer':'Confirmar listo'}</button>:null}</article>)}</div><CompletionStep entry={selected} write={write} busy={busy} complete={complete}/></section><div className="preparation-side"><NextStep entry={selected} write={write} busy={busy} start={()=>void start()} complete={complete}/><section className="ops-detail-card preparation-summary"><header><h2>Resumen del pedido</h2></header><dl><dt>Pedido</dt><dd><a href={runtime.orderHref?.(selected.order.id) ?? detailHref('orders',selected.order.id)}>{selected.order.number}</a></dd><dt>Cliente</dt><dd>{customerName(selected.order)}</dd><dt>Productos</dt><dd>{selected.items.length} {selected.items.length===1?'producto':'productos'}</dd><dt>Total</dt><dd>{money(selected.order.total,selected.order.currency)}</dd><dt>Nodo</dt><dd>{nodes[selected.preparation?.node_id||selected.order.branch_id]||'Nodo del pedido'}</dd></dl></section></div></div></div>}
  </section>;
}
