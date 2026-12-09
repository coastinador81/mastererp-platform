import React,{useCallback,useEffect,useState}from'react';
import FinanceIcon from '../../../2.2-finance/src/FinanceIcon.jsx';
import LoadingState from '../../../../shared/loading-state/LoadingState.jsx';
import './delivery-configuration.css';
import './delivery-configuration-enhancements.css';
import Toast from '../../../../shared/toast/Toast.jsx';
import EcommerceHelp from '../../src/EcommerceHelp.jsx';

const call=(runtime,path,options={})=>runtime.request(runtime.api+path,{...options,headers:{'X-Tenant-Id':runtime.tenant,'Content-Type':'application/json',...(options.headers||{})}});
const label=type=>({PICKUP:'Retiro en tienda',OWN_DELIVERY:'Delivery',EXTERNAL_CARRIER:'Transportista externo'}[type]||type);
const icon=type=>({PICKUP:'location',OWN_DELIVERY:'truck',EXTERNAL_CARRIER:'route'}[type]||'truck');
const nodeLabel=(method,id,index)=>method.configuration?.nodes?.find(node=>node.id===id)?.name||`Nodo configurado ${index+1}`;
const nodeDetail=(method,id)=>{const node=method.configuration?.nodes?.find(item=>item.id===id),location=node?.location||{};return location.address||(!node?.accepts_orders?'No acepta pedidos actualmente':'Disponible para esta tienda');};
const byPosition=(left,right)=>left.position-right.position;
export default function DeliveryConfiguration({runtime}){return <DeliverySession key={`${runtime.tenant}:${runtime.company}:${runtime.store}`} runtime={runtime}/>;}
function DeliverySession({runtime}){
 const {api,company,tenant,request,store,stores}=runtime;
 const [methods,setMethods]=useState([]),[selected,setSelected]=useState([]);
 const [methodStatus,setMethodStatus]=useState('loading'),[storeStatus,setStoreStatus]=useState('loading');
 const [reload,setReload]=useState(0);
 const [dragged,setDragged]=useState(''),[dropTarget,setDropTarget]=useState('');
 const [selecting,setSelecting]=useState(false),[saving,setSaving]=useState(false);
 const [error,setError]=useState(''),[message,setMessage]=useState('');
 const writable=runtime.permissions.includes('digital_sales.ecommerce.write');
 const configurationReady=Boolean(store&&methodStatus==='ready'&&storeStatus==='ready');
 const loading=methodStatus==='loading'||Boolean(store&&storeStatus==='loading');
 function reloadConfiguration(){
  runtime.invalidateReads?.();
  setError('');setMessage('');setMethodStatus('loading');setStoreStatus('loading');
  setReload(current=>current+1);
 }
 useEffect(()=>{
  let live=true;
  const scope={api,company,tenant,request};
  setMethodStatus('loading');
  call(scope,`/v1/companies/${company}/delivery-methods?active=true&limit=100`)
   .then(data=>{if(live){setMethods(Array.isArray(data.items)?data.items:[]);setMethodStatus('ready');}})
   .catch(()=>{if(live){setMethodStatus('error');setError('No pudimos consultar los métodos de entrega.');}});
  return()=>{live=false;};
 },[api,company,tenant,request,reload]);
 useEffect(()=>{
  setStoreStatus('loading');setSelected([]);setMessage('');
  if(!store)return;
  let live=true;
  call({api,company,tenant,request},`/v1/companies/${company}/stores/${store}/delivery-methods`)
   .then(data=>{if(live){setSelected(Array.isArray(data.items)?[...data.items].sort(byPosition):[]);setStoreStatus('ready');}})
   .catch(()=>{if(live){setStoreStatus('error');setError('No pudimos consultar la configuración de entrega de esta tienda.');}});
  return()=>{live=false;};
 },[api,company,tenant,request,store,reload]);
 async function changeStore(value){
  setSelecting(true);setError('');setMessage('');
  try{await runtime.selectStore(value);}
  catch{setError('No pudimos cambiar la tienda seleccionada.');}
  finally{setSelecting(false);}
 }
 const key=(method,node)=>`${method}:${node}`;
 const current=(method,node)=>selected.find(item=>key(item.method_id,item.node_id)===key(method,node));
 const canReorder=writable&&configurationReady&&!saving&&!selecting;
 function moveOption(optionKey,targetIndex){
  if(!canReorder)return;
  setSelected(rows=>{
   const sourceIndex=rows.findIndex(item=>key(item.method_id,item.node_id)===optionKey);
   if(sourceIndex<0||sourceIndex===targetIndex||targetIndex<0||targetIndex>=rows.length)return rows;
   const next=[...rows];
   const [option]=next.splice(sourceIndex,1);
   next.splice(targetIndex,0,option);
   return next;
  });
 }
 const toggle=(method,node,enabled)=>setSelected(rows=>{const id=key(method,node);if(enabled){const next=[...rows.filter(item=>key(item.method_id,item.node_id)!==id),{method_id:method,node_id:node,enabled:true,position:(rows.length+1)*10,default:rows.length===0&&!rows.some(item=>item.default),configuration:{}}];if(!next.some(item=>item.default)&&next.length)next[0]={...next[0],default:true};return next;}const removed=rows.find(item=>key(item.method_id,item.node_id)===id),next=rows.filter(item=>key(item.method_id,item.node_id)!==id);if(removed?.default&&next.length)next[0]={...next[0],default:true};return next;});
 const makeDefault=(method,node)=>setSelected(rows=>rows.map(item=>({...item,default:key(item.method_id,item.node_id)===key(method,node)})));
 const activeStore=stores.find(item=>item.id===store),published=configurationReady?selected.length:0;
 async function save(){if(!configurationReady||!writable||selecting||saving)return;setSaving(true);setError('');setMessage('');try{const data=await call(runtime,`/v1/companies/${runtime.company}/stores/${store}/delivery-methods`,{method:'PUT',body:JSON.stringify({items:selected.map((item,index)=>({method_id:item.method_id,node_id:item.node_id,enabled:true,position:(index+1)*10,default:Boolean(item.default),configuration:item.configuration||{}}))})});setSelected(Array.isArray(data.items)?[...data.items].sort(byPosition):[]);setMessage('Métodos de entrega publicados para esta tienda.');}catch{setError('No se pudo guardar. Verifica que los métodos y nodos continúen activos.');}finally{setSaving(false);}}
 return <section className="canonical-module delivery-config-module"><div className="page-heading"><div><nav className="supplier-breadcrumb"><span>E-commerce</span><span>/</span><span className="current">Configuración</span></nav><h1>Entrega por tienda</h1><p className="supplier-subtitle">Elige cuáles métodos definidos en Transportes verá el cliente en cada tienda.</p></div><div className="delivery-page-actions"><EcommerceHelp runtime={runtime} tourKey="store-delivery" version={3} steps={[{target:'[data-tour="store"]',title:'Elige la tienda',text:'Cada tienda publica su propia combinación de métodos y nodos.'},{target:'[data-tour="methods"]',title:writable?'Habilita y prioriza':'Consulta las opciones publicadas',text:writable?'Activa las opciones visibles y marca la predeterminada.':'Revisa los métodos disponibles por sede.'},...(writable?[
 {target:'[data-tour="methods"]',title:'Elige la opción predeterminada',text:'Abre un método, habilita la sede y marca Usar como predeterminada en una sola combinación.'},
 {target:'[data-tour="delivery-order"]',title:'Ordena las opciones',text:'Arrastra las opciones o usa las flechas del teclado. El orden se publica al guardar.'},
 {target:'[data-tour="save"]',title:'Guarda y publica',text:'Guarda los cambios de la tienda seleccionada.'}]:[]),
 {target:'[data-tour="delivery-refresh"]',title:'Vuelve a cargar',text:'Actualizar recupera la configuración guardada de la tienda seleccionada.'}]}/><button className="ops-button secondary" data-tour="delivery-refresh" onClick={reloadConfiguration} disabled={loading||saving||selecting}>Actualizar</button></div></div>
 <Toast message={error} tone="error" onClose={()=>setError('')}/><Toast message={!error&&message} tone="success" onClose={()=>setMessage('')}/>
 <div className="panel delivery-config-panel"><div className="delivery-store-bar" data-tour="store"><label className="delivery-store"><span>Tienda que estás configurando</span><select value={store} disabled={selecting||saving} onChange={event=>void changeStore(event.target.value)}>{stores.map(item=><option key={item.id} value={item.id}>{item.name}</option>)}</select></label><div className="delivery-store-summary"><span>{published}</span><div><strong>{published===1?'opción publicada':'opciones publicadas'}</strong><small>en {activeStore?.name||'esta tienda'}</small></div></div></div>
 <section aria-labelledby="delivery-options-heading">
 <div className="delivery-config-intro"><div><h2 id="delivery-options-heading">Opciones disponibles para el cliente</h2><p>Marca “Disponible en checkout” para publicar una combinación de método y nodo. Luego elige una sola opción predeterminada.</p></div><a href="https://transporte-dev.uonify.com/#/delivery-methods">Administrar en Transportes →</a></div>
 {store&&loading&&methodStatus!=='error'&&storeStatus!=='error'?<LoadingState label="Cargando métodos de entrega…"/>:configurationReady&&methods.length?<div className="delivery-method-list" data-tour="methods">{methods.map(method=>{const nodes=method.configuration?.node_ids||[],enabled=nodes.filter(node=>current(method.id,node)).length;return <details key={method.id} className="delivery-method-card"><summary><span className="delivery-method-icon"><FinanceIcon name={icon(method.type)}/></span><div><span className="delivery-method-type">{label(method.type)}</span><h2>{method.name}</h2><p>{method.description||'Sin descripción adicional.'}</p></div><span className={`delivery-method-count ${enabled?'active':''}`}>{enabled} de {nodes.length}</span><span className="delivery-accordion-chevron" aria-hidden="true">›</span></summary>{nodes.length?<div className="delivery-node-list">{nodes.map((node,index)=>{const item=current(method.id,node),name=nodeLabel(method,node,index);return <div className={`delivery-node-row ${item?'enabled':''}`} key={node}><label className="delivery-node-toggle"><input type="checkbox" checked={Boolean(item)} disabled={!writable||saving} onChange={event=>toggle(method.id,node,event.target.checked)}/><span className="delivery-switch" aria-hidden="true"/><span><strong>{name}</strong><small>{nodeDetail(method,node)}</small></span></label>{item?<label className="delivery-default" data-tour="default"><input type="radio" name="defaultDelivery" checked={Boolean(item.default)} disabled={!writable||saving} onChange={()=>makeDefault(method.id,node)}/><span>{item.default?'Predeterminada':'Usar como predeterminada'}</span></label>:<span className="delivery-hidden">No disponible en checkout</span>}</div>})}</div>:<p className="notice error">Este método todavía no tiene nodos elegibles. Configúralos primero en Transportes.</p>}</details>;})}</div>:configurationReady?<div className="operation-empty delivery-config-empty"><FinanceIcon name="route"/><h2>No hay métodos activos</h2><p>Crea y activa un método en Transportes; luego aparecerá aquí para asociarlo con la tienda.</p><a className="ops-button primary" href="https://transporte-dev.uonify.com/#/delivery-methods">+ Crear método en Transportes</a></div>:null}
 {configurationReady&&selected.length>0&&<div className="delivery-publication" data-tour="delivery-order">
  {canReorder&&selected.length>1&&<p>Arrastra las opciones publicadas para ordenarlas. Con el teclado, usa las flechas arriba y abajo.</p>}
  <ol aria-label="Opciones publicadas">{selected.map((item,index)=>{
   const optionKey=key(item.method_id,item.node_id);
   const method=methods.find(value=>value.id===item.method_id);
   const nodeIndex=method?.configuration?.node_ids?.indexOf(item.node_id)??-1;
   const title=method?method.name+' · '+nodeLabel(method,item.node_id,nodeIndex):'Método publicado';
   return <li key={optionKey} data-drop-target={dropTarget===optionKey||undefined}
    style={dropTarget===optionKey?{outline:'2px solid var(--app-accent, currentColor)',outlineOffset:-2}:undefined}
    onDragOver={event=>{if(canReorder&&dragged){event.preventDefault();event.dataTransfer.dropEffect='move';setDropTarget(optionKey);}}}
    onDrop={event=>{if(!dragged)return;event.preventDefault();moveOption(dragged,index);setDragged('');setDropTarget('');}}
    onDragEnd={()=>{setDragged('');setDropTarget('');}}>
    <div className="delivery-publication-row">
     <div className="delivery-publication-copy">
      <strong>{method?.name||'Método publicado'}</strong>
      {method&&<small>{nodeLabel(method,item.node_id,nodeIndex)}</small>}
      {item.default&&<span className="delivery-publication-default">Predeterminada</span>}
     </div>
     {canReorder&&selected.length>1&&<button type="button" className="ops-button secondary" draggable
      aria-label={`Reordenar ${title}, posición ${index+1} de ${selected.length}`}
      onDragStart={event=>{event.dataTransfer.setData('text/plain',optionKey);event.dataTransfer.effectAllowed='move';setDragged(optionKey);}}
      onKeyDown={event=>{
       if(event.key!=='ArrowUp'&&event.key!=='ArrowDown')return;
       event.preventDefault();moveOption(optionKey,index+(event.key==='ArrowUp'?-1:1));
      }}>↕</button>}
    </div>
   </li>;
  })}</ol>
 </div>}
 </section>
 {writable?<div className="delivery-actions" data-tour="save"><button className="ops-button primary" disabled={!configurationReady||selecting||saving} onClick={()=>void save()}>{saving?'Guardando…':'Guardar configuración'}</button></div>:<p>Acceso de solo lectura.</p>}</div></section>;
}
