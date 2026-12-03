import React, {useCallback, useEffect, useState} from 'react';
import '../../../2.3-ecommerce/2.3.4-catalog/src/catalog.css';
import './deliveryMethods.css';
import './pricingGuide.css';
import './deliveryMethodsEnhancements.css';
import {buildPricingRule} from './deliveryPricing.mjs';
import Toast from '../../../../shared/toast/Toast.jsx';
import GuidedHelp from '../../../../shared/guided-help/GuidedHelp.jsx';
import {driver} from 'driver.js';
import 'driver.js/dist/driver.css';
import {canManageDeliveryMethods} from './deliveryMethodAccess.mjs';

const labels={PICKUP:'Retiro en tienda',OWN_DELIVERY:'Delivery propio',EXTERNAL_CARRIER:'Transportista externo'};
const emptyForm=currency=>({type:'PICKUP',name:'',description:'',priority:'100',node_ids:[],pricing_kind:'FREE',currency,base_fee:'0',percentage:'5',minimum_fee:'',maximum_fee:'',included_km:'5',per_extra_km:'.5',maximum_km:'15',free_from:'',simulation_subtotal:'50',simulation_distance:'8'});

const call=(runtime,path,options={})=>runtime.request(runtime.api+path,{...options,headers:{'X-Tenant-Id':runtime.tenant,'Content-Type':'application/json',...(options.headers||{})}});

export default function DeliveryMethods({runtime}){
 const currency=String(runtime.companyProfile?.base_currency_code||'').trim().toUpperCase(),empty=emptyForm(currency);
 const currencyReady=/^[A-Z]{3}$/.test(currency);
 const [items,setItems]=useState([]),[nodes,setNodes]=useState([]),[form,setForm]=useState(()=>emptyForm(currency));
 const [creating,setCreating]=useState(false);
 const [editing,setEditing]=useState(null);
 const [archivedView,setArchivedView]=useState(false);
 const [loading,setLoading]=useState(true),[saving,setSaving]=useState(false),[error,setError]=useState(''),[notice,setNotice]=useState(''),[dragging,setDragging]=useState(null);
 const base=`/v1/companies/${runtime.company}`;
 const canWrite=canManageDeliveryMethods(runtime.permissions);
 useEffect(()=>{setForm(current=>({...current,currency}));},[currency]);
 const load=useCallback(async()=>{
  setLoading(true);setError('');
  try{
   const methodQuery=archivedView?'?status=ARCHIVED&limit=100':'?limit=100';
   const [methods,nodeData]=await Promise.all([call(runtime,`${base}/delivery-methods${methodQuery}`),call(runtime,`${base}/nodes?limit=100`)]);
   setItems(methods.items||[]);setNodes(nodeData.items||nodeData||[]);
  }catch(e){setError(e?.message||'No fue posible cargar los métodos de entrega.');}
  finally{setLoading(false);}
 },[runtime,base,archivedView]);
 useEffect(()=>{load();},[load]);
 const change=(key,value)=>setForm(current=>({...current,[key]:value}));
 const toggleNode=id=>change('node_ids',form.node_ids.includes(id)?form.node_ids.filter(value=>value!==id):[...form.node_ids,id]);
 const openCreate=()=>{setEditing(null);setForm(empty);setCreating(true);};
 const openEdit=item=>{const rule=item.configuration?.pricing_rules?.[0]||{};setEditing(item);setForm({...empty,type:item.type,name:item.name||'',description:item.description||'',priority:String(item.priority??100),node_ids:item.configuration?.node_ids||[],pricing_kind:rule.kind||'FREE',currency,base_fee:String(rule.base_fee??0),percentage:String(rule.percentage??5),minimum_fee:String(rule.minimum_fee??''),maximum_fee:String(rule.maximum_fee??''),included_km:String(rule.included_km??5),per_extra_km:String(rule.per_extra_km??.5),maximum_km:String(rule.maximum_km??15),free_from:String(rule.free_from??'')});setCreating(true);};
 async function save(event){
  event.preventDefault();setSaving(true);setError('');setNotice('');
  if(!currencyReady){setSaving(false);setError('No se cargó la moneda base de la empresa. Actualiza el contexto antes de guardar.');return;}
  const rule=buildPricingRule(form);
  try{
   const payload={name:form.name.trim(),description:form.description.trim()||null,configuration:{node_ids:form.node_ids,pricing_rules:[rule]}};
   if(editing)await call(runtime,`${base}/delivery-methods/${editing.id}`,{method:'PATCH',body:JSON.stringify({version:editing.version,priority:Number(form.priority),...payload})});
   else await call(runtime,`${base}/delivery-methods`,{method:'POST',headers:{'Idempotency-Key':crypto.randomUUID()},body:JSON.stringify({type:form.type,...payload})});
   setForm(empty);setEditing(null);setCreating(false);setNotice(editing?'Método de entrega actualizado.':'Método creado. Revísalo y actívalo cuando esté listo para publicarse.');await load();
  }catch(e){setError(e?.message||'No fue posible crear el método de entrega.');}
  finally{setSaving(false);}
 }
 async function reorder(dragId,targetId){
  if(!dragId||dragId===targetId)return;
  const next=[...items],from=next.findIndex(item=>item.id===dragId),to=next.findIndex(item=>item.id===targetId);if(from<0||to<0)return;
  const [moved]=next.splice(from,1);next.splice(to,0,moved);setItems(next);setDragging(null);setSaving(true);setError('');setNotice('');
  try{for(const [index,item] of next.filter(value=>!value.archived_at).entries())await call(runtime,`${base}/delivery-methods/${item.id}`,{method:'PATCH',body:JSON.stringify({version:item.version,priority:(index+1)*10})});setNotice('Orden de métodos actualizado.');await load();}catch(e){setError(e?.message||'No se pudo guardar el orden.');await load();}finally{setSaving(false);}
 }
 async function toggle(item){
  setSaving(true);setError('');setNotice('');
  try{
   await call(runtime,`${base}/delivery-methods/${item.id}`,{method:'PATCH',body:JSON.stringify({version:item.version,active:!item.active})});
   setNotice(item.active?'Método pausado.':'Método activado.');await load();
  }catch(e){setError(e?.message||'No fue posible cambiar el estado.');}
  finally{setSaving(false);}
 }
 async function archive(item){
  const reason=window.prompt('Motivo del archivado lógico:','');if(!reason||reason.trim().length<3)return;
  setSaving(true);setError('');setNotice('');try{await call(runtime,`${base}/delivery-methods/${item.id}/archive`,{method:'POST',body:JSON.stringify({version:item.version,reason:reason.trim()})});setNotice('Método archivado. Se conserva su historial y dejó de publicarse.');await load();}catch(e){setError(e?.message||'No fue posible archivar el método.');}finally{setSaving(false);}
 }
 async function restore(item){
  const reason=window.prompt('Motivo para desarchivar el método:','');if(!reason||reason.trim().length<3)return;
  setSaving(true);setError('');setNotice('');try{await call(runtime,`${base}/delivery-methods/${item.id}/restore`,{method:'POST',body:JSON.stringify({version:item.version,reason:reason.trim()})});setNotice('Método desarchivado como inactivo. Revisa nodos, cobertura y tarifas antes de activarlo o publicarlo.');await load();}catch(e){setError(e?.message||'No fue posible desarchivar el método.');}finally{setSaving(false);}
 }
 return <div className="delivery-methods">
  <header className="cat-heading"><div><nav>Transporte / Configuración</nav><h1>{archivedView?'Métodos archivados':'Métodos de entrega'}</h1><p>{archivedView?'Consulta el historial y desarchiva como inactivo para revisarlo.':'Define cómo recibe sus pedidos el cliente en cada empresa y nodo.'}</p></div><div className="delivery-heading-actions"><GuidedHelp createTour={driver} tourKey="transport-delivery-methods" scope={`${runtime.tenant}.${runtime.company}`} version={3} steps={canWrite?[{target:'[data-tour="create-method"]',title:'Crea un método',text:'Elige retiro, delivery propio o un transportista externo.'},{target:'[data-tour="method-list"]',title:'Configura y ordena los métodos',text:'Edita nodos y tarifas, arrastra para ordenar, activa, pausa o archiva conservando el historial.'}]:[{target:'[data-tour="method-list"]',title:'Consulta los métodos',text:'Revisa tipos, nodos, prioridad y estado. Tu rol no permite modificar esta configuración.'}]}/><button className="secondary" aria-pressed={archivedView} onClick={()=>{setArchivedView(value=>!value);setCreating(false);setEditing(null);}}>{archivedView?'Ver activos':'Archivados'}</button>{canWrite&&!archivedView?<button className="primary" data-tour="create-method" onClick={creating?()=>{setCreating(false);setEditing(null);}:openCreate}>{creating?'Cerrar formulario':'+ Nuevo método'}</button>:null}</div></header>
  <Toast message={error} tone="error" onClose={()=>setError('')}/><Toast message={!error&&notice} tone="success" onClose={()=>setNotice('')}/>
  {!currencyReady?<div className="notice error" role="alert">No se pudo determinar la moneda base de esta empresa. Actualiza la sesión antes de configurar tarifas.</div>:null}
  <div className={`delivery-layout ${creating?'creating':''}`}>
   <section className="cat-surface" data-tour="method-list"><div className="delivery-title"><div><h2>{archivedView?'Historial archivado':'Métodos configurados'}</h2><p>{items.length} en esta empresa</p></div><button onClick={load} disabled={loading}>Actualizar</button></div>
    {loading?<p role="status">Cargando métodos…</p>:items.length?<><p className="delivery-order-help">{canWrite?'Arrastra los métodos para cambiar su prioridad. El primero tendrá la prioridad más alta.':'Consulta ordenada por prioridad; tu rol no permite modificarla.'}</p><div className="delivery-list">{items.map(item=><article key={item.id} draggable={canWrite&&!saving&&!item.archived_at} className={`${dragging===item.id?'is-dragging':''} ${item.archived_at?'is-archived':''}`} onDragStart={()=>setDragging(item.id)} onDragOver={event=>event.preventDefault()} onDrop={()=>void reorder(dragging,item.id)} onDragEnd={()=>setDragging(null)}>
     <div><span className={`delivery-type ${item.active?'active':''}`}>{labels[item.type]||item.type}</span><h3>{item.name}</h3><p>{item.description||'Sin descripción'}</p><small>{(item.configuration?.node_ids||[]).length} nodos · Prioridad {item.priority}</small></div>
     <div className="delivery-row-actions">{item.archived_at?<><span>Archivado</span>{canWrite?<button className="secondary" disabled={saving} onClick={()=>void restore(item)}>Desarchivar</button>:null}</>:canWrite?<><button className="secondary" disabled={saving} onClick={()=>openEdit(item)}>Editar</button><button className={item.active?'secondary':'primary'} disabled={saving} onClick={()=>toggle(item)}>{item.active?'Pausar':'Activar'}</button><button className="secondary" disabled={saving} onClick={()=>void archive(item)}>Archivar</button></>:null}</div>
    </article>)}</div></>:<div className="cat-empty delivery-empty"><h2>{archivedView?'No hay métodos archivados':'Aún no hay métodos de entrega'}</h2><p>{archivedView?'Los métodos archivados aparecerán aquí.':canWrite?'Comienza con Retiro en tienda o Delivery propio.':'Tu rol permite consultar esta configuración, pero no crear métodos.'}</p>{canWrite&&!archivedView?<button className="primary" onClick={openCreate}>+ Crear primer método</button>:null}</div>}
   </section>
   {creating?<form className="cat-surface delivery-form" data-tour="method-form" onSubmit={save}><div className="delivery-form-heading"><div><h2>{editing?'Editar método':'Nuevo método'}</h2><p>Configura cobertura y tarifa antes de activarlo.</p></div><button type="button" className="secondary" onClick={()=>{setCreating(false);setEditing(null);}} aria-label="Cerrar formulario">×</button></div>
    <label>Tipo<select disabled={Boolean(editing)} value={form.type} onChange={e=>{change('type',e.target.value);if(e.target.value==='PICKUP')change('pricing_kind','FREE');}}>{Object.entries(labels).map(([value,label])=><option key={value} value={value}>{label}</option>)}</select></label>
    <label>Nombre<input required minLength="2" maxLength="120" value={form.name} onChange={e=>change('name',e.target.value)} placeholder="Ej. Retiro en sede principal"/></label>
    <label>Descripción<textarea value={form.description} onChange={e=>change('description',e.target.value)} placeholder="Tiempo estimado y condiciones visibles para administración"/></label>
    {editing?<label>Prioridad<input type="number" min="0" max="10000" step="1" value={form.priority} onChange={e=>change('priority',e.target.value)}/><small>Los números menores aparecen primero.</small></label>:null}
    <fieldset><legend>Nodos disponibles</legend>{nodes.length?nodes.map(node=><label className="node-option" key={node.id}><input type="checkbox" checked={form.node_ids.includes(node.id)} onChange={()=>toggleNode(node.id)}/><span>{node.name}<small>{node.status}</small></span></label>):<p>No hay nodos operativos para asignar.</p>}</fieldset>
    <PricingGuide form={form} change={change} runtime={runtime} base={base}/>
    <button className="primary" disabled={saving||!currencyReady||!form.name.trim()}>{saving?'Guardando…':editing?'Guardar cambios':'Crear método inactivo'}</button>
   </form>:null}
  </div>
 </div>;
}

function PricingGuide({form,change,runtime,base}){const[result,setResult]=useState(null),[previewing,setPreviewing]=useState(false),[previewError,setPreviewError]=useState('');const rule=buildPricingRule(form),currencyReady=/^[A-Z]{3}$/.test(rule.currency),percentage=['PERCENTAGE','MIXED'].includes(rule.kind),distance=['DISTANCE','MIXED'].includes(rule.kind);const preview=async()=>{if(!currencyReady){setPreviewError('No se cargó la moneda base de la empresa.');return;}setPreviewing(true);setPreviewError('');try{setResult(await call(runtime,`${base}/delivery-methods/quote-preview`,{method:'POST',body:JSON.stringify({rule,subtotal:Number(form.simulation_subtotal)||0,distance_km:Number(form.simulation_distance)||0})}));}catch(e){setResult(null);setPreviewError(e?.message||'No fue posible simular la tarifa.');}finally{setPreviewing(false);}};return <fieldset className="pricing-guide"><legend>3. Define y prueba la tarifa</legend><label>Cómo calcular<select value={form.pricing_kind} onChange={e=>{change('pricing_kind',e.target.value);setResult(null);}}><option value="FREE">Gratis</option><option value="FIXED">Importe fijo</option><option value="PERCENTAGE">Porcentaje del carrito</option><option value="DISTANCE">Según distancia</option><option value="MIXED">Fórmula combinada</option></select></label>{rule.kind!=='FREE'?<div className="delivery-price"><label>Moneda<input value={form.currency} disabled/><small>La tarifa usa la moneda base de la empresa.</small></label><label>Tarifa base<input type="number" min="0" step="0.01" value={form.base_fee} onChange={e=>change('base_fee',e.target.value)}/></label></div>:null}{percentage?<div className="delivery-price"><label>Porcentaje<input type="number" min="0" step="0.01" value={form.percentage} onChange={e=>change('percentage',e.target.value)}/></label><label>Mínimo<input type="number" min="0" step="0.01" value={form.minimum_fee} onChange={e=>change('minimum_fee',e.target.value)}/></label><label>Máximo<input type="number" min="0" step="0.01" value={form.maximum_fee} onChange={e=>change('maximum_fee',e.target.value)}/></label></div>:null}{distance?<div className="delivery-price"><label>Km incluidos<input type="number" min="0" step="0.1" value={form.included_km} onChange={e=>change('included_km',e.target.value)}/></label><label>Por km adicional<input type="number" min="0" step="0.01" value={form.per_extra_km} onChange={e=>change('per_extra_km',e.target.value)}/></label><label>Distancia máxima<input type="number" min="0" step="0.1" value={form.maximum_km} onChange={e=>change('maximum_km',e.target.value)}/></label></div>:null}<label>Envío gratuito desde<input type="number" min="0" step="0.01" value={form.free_from} onChange={e=>change('free_from',e.target.value)} placeholder="Opcional"/></label><section className="delivery-simulator"><strong>Simular antes de activar</strong><div className="delivery-price"><label>Subtotal<input type="number" min="0" step="0.01" value={form.simulation_subtotal} onChange={e=>change('simulation_subtotal',e.target.value)}/></label><label>Distancia km<input type="number" min="0" step="0.1" value={form.simulation_distance} onChange={e=>change('simulation_distance',e.target.value)}/></label></div><button type="button" className="secondary" disabled={previewing||!currencyReady} onClick={()=>void preview()}>{previewing?'Calculando…':'Calcular tarifa'}</button>{previewError?<p className="form-error">{previewError}</p>:result?<p>{result.eligible?<>Resultado: <b>{result.currency} {Number(result.fee).toFixed(2)}</b></>:'La dirección quedaría fuera de cobertura.'}</p>:null}<small>Esta vista previa y el checkout usan el mismo calculador del backend.</small></section></fieldset>}
