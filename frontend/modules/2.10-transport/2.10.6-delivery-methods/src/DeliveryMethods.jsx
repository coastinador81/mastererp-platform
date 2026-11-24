import React, {useCallback, useEffect, useState} from 'react';
import '../../../2.3-ecommerce/2.3.4-catalog/src/catalog.css';
import './deliveryMethods.css';
import './pricingGuide.css';
import './deliveryMethodsEnhancements.css';
import {buildPricingRule,simulatePricing} from './deliveryPricing.mjs';

const labels={PICKUP:'Retiro en tienda',OWN_DELIVERY:'Delivery propio',EXTERNAL_CARRIER:'Transportista externo'};
const empty={type:'PICKUP',name:'',description:'',node_ids:[],pricing_kind:'FREE',currency:'USD',base_fee:'0',percentage:'5',minimum_fee:'',maximum_fee:'',included_km:'5',per_extra_km:'.5',maximum_km:'15',free_from:'',simulation_subtotal:'50',simulation_distance:'8'};

const call=(runtime,path,options={})=>runtime.request(runtime.api+path,{...options,headers:{'X-Tenant-Id':runtime.tenant,'Content-Type':'application/json',...(options.headers||{})}});

export default function DeliveryMethods({runtime}){
 const [items,setItems]=useState([]),[nodes,setNodes]=useState([]),[form,setForm]=useState(empty);
 const [creating,setCreating]=useState(false);
 const [loading,setLoading]=useState(true),[saving,setSaving]=useState(false),[error,setError]=useState(''),[notice,setNotice]=useState('');
 const base=`/v1/companies/${runtime.company}`;
 const load=useCallback(async()=>{
  setLoading(true);setError('');
  try{
   const [methods,nodeData]=await Promise.all([call(runtime,`${base}/delivery-methods?limit=100`),call(runtime,`${base}/nodes?limit=100`)]);
   setItems(methods.items||[]);setNodes(nodeData.items||nodeData||[]);
  }catch(e){setError(e?.message||'No fue posible cargar los métodos de entrega.');}
  finally{setLoading(false);}
 },[runtime,base]);
 useEffect(()=>{load();},[load]);
 const change=(key,value)=>setForm(current=>({...current,[key]:value}));
 const toggleNode=id=>change('node_ids',form.node_ids.includes(id)?form.node_ids.filter(value=>value!==id):[...form.node_ids,id]);
 async function create(event){
  event.preventDefault();setSaving(true);setError('');setNotice('');
  const rule=buildPricingRule(form);
  try{
   await call(runtime,`${base}/delivery-methods`,{method:'POST',headers:{'Idempotency-Key':crypto.randomUUID()},body:JSON.stringify({type:form.type,name:form.name.trim(),description:form.description.trim()||null,configuration:{node_ids:form.node_ids,pricing_rules:[rule]}})});
   setForm(empty);setCreating(false);setNotice('Método creado. Revísalo y actívalo cuando esté listo para publicarse.');await load();
  }catch(e){setError(e?.message||'No fue posible crear el método de entrega.');}
  finally{setSaving(false);}
 }
 async function toggle(item){
  setSaving(true);setError('');setNotice('');
  try{
   await call(runtime,`${base}/delivery-methods/${item.id}`,{method:'PATCH',body:JSON.stringify({version:item.version,active:!item.active})});
   setNotice(item.active?'Método pausado.':'Método activado.');await load();
  }catch(e){setError(e?.message||'No fue posible cambiar el estado.');}
  finally{setSaving(false);}
 }
 return <div className="delivery-methods">
  <header className="cat-heading"><div><nav>Transporte / Configuración</nav><h1>Métodos de entrega</h1><p>Define cómo recibe sus pedidos el cliente en cada empresa y nodo.</p></div><button className="primary" onClick={()=>setCreating(value=>!value)}>{creating?'Cerrar formulario':'+ Nuevo método'}</button></header>
  <section className="delivery-guide" aria-label="Flujo recomendado"><strong>Configuración guiada</strong><ol><li>Crea el método</li><li>Asigna nodos</li><li>Define la tarifa</li><li>Valida y activa</li></ol><p>Los métodos nuevos permanecen inactivos para evitar ofrecer una entrega incompleta en la tienda.</p></section>
  {error?<div className="notice error" role="alert">{error}</div>:null}{notice?<div className="notice" role="status">{notice}</div>:null}
  <div className={`delivery-layout ${creating?'creating':''}`}>
   <section className="cat-surface"><div className="delivery-title"><div><h2>Métodos configurados</h2><p>{items.length} en esta empresa</p></div><button onClick={load} disabled={loading}>Actualizar</button></div>
    {loading?<p role="status">Cargando métodos…</p>:items.length?<div className="delivery-list">{items.map(item=><article key={item.id}>
     <div><span className={`delivery-type ${item.active?'active':''}`}>{labels[item.type]||item.type}</span><h3>{item.name}</h3><p>{item.description||'Sin descripción'}</p><small>{(item.configuration?.node_ids||[]).length} nodos · Prioridad {item.priority}</small></div>
     <button className={item.active?'secondary':'primary'} disabled={saving} onClick={()=>toggle(item)}>{item.active?'Pausar':'Activar'}</button>
    </article>)}</div>:<div className="cat-empty delivery-empty"><h2>Aún no hay métodos de entrega</h2><p>Comienza con Retiro en tienda o Delivery propio.</p><button className="primary" onClick={()=>setCreating(true)}>+ Crear primer método</button></div>}
   </section>
   {creating?<form className="cat-surface delivery-form" onSubmit={create}><div className="delivery-form-heading"><div><h2>Nuevo método</h2><p>Configura cobertura y tarifa antes de activarlo.</p></div><button type="button" className="secondary" onClick={()=>setCreating(false)} aria-label="Cerrar formulario">×</button></div>
    <label>Tipo<select value={form.type} onChange={e=>{change('type',e.target.value);if(e.target.value==='PICKUP')change('pricing_kind','FREE');}}>{Object.entries(labels).map(([value,label])=><option key={value} value={value}>{label}</option>)}</select></label>
    <label>Nombre<input required minLength="2" maxLength="120" value={form.name} onChange={e=>change('name',e.target.value)} placeholder="Ej. Retiro en sede principal"/></label>
    <label>Descripción<textarea value={form.description} onChange={e=>change('description',e.target.value)} placeholder="Tiempo estimado y condiciones visibles para administración"/></label>
    <fieldset><legend>Nodos disponibles</legend>{nodes.length?nodes.map(node=><label className="node-option" key={node.id}><input type="checkbox" checked={form.node_ids.includes(node.id)} onChange={()=>toggleNode(node.id)}/><span>{node.name}<small>{node.status}</small></span></label>):<p>No hay nodos operativos para asignar.</p>}</fieldset>
    <PricingGuide form={form} change={change}/>
    <button className="primary" disabled={saving||!form.name.trim()}>{saving?'Guardando…':'Crear método inactivo'}</button>
   </form>:null}
  </div>
 </div>;
}

function PricingGuide({form,change}){const rule=buildPricingRule(form),result=simulatePricing(rule,form.simulation_subtotal,form.simulation_distance),percentage=['PERCENTAGE','MIXED'].includes(rule.kind),distance=['DISTANCE','MIXED'].includes(rule.kind);return <fieldset className="pricing-guide"><legend>3. Define y prueba la tarifa</legend><label>Cómo calcular<select value={form.pricing_kind} onChange={e=>change('pricing_kind',e.target.value)}><option value="FREE">Gratis</option><option value="FIXED">Importe fijo</option><option value="PERCENTAGE">Porcentaje del carrito</option><option value="DISTANCE">Según distancia</option><option value="MIXED">Fórmula combinada</option></select></label>{rule.kind!=='FREE'?<div className="delivery-price"><label>Moneda<select value={form.currency} onChange={e=>change('currency',e.target.value)}><option>USD</option><option>VES</option></select></label><label>Tarifa base<input type="number" min="0" step="0.01" value={form.base_fee} onChange={e=>change('base_fee',e.target.value)}/></label></div>:null}{percentage?<div className="delivery-price"><label>Porcentaje<input type="number" min="0" step="0.01" value={form.percentage} onChange={e=>change('percentage',e.target.value)}/></label><label>Mínimo<input type="number" min="0" step="0.01" value={form.minimum_fee} onChange={e=>change('minimum_fee',e.target.value)}/></label><label>Máximo<input type="number" min="0" step="0.01" value={form.maximum_fee} onChange={e=>change('maximum_fee',e.target.value)}/></label></div>:null}{distance?<div className="delivery-price"><label>Km incluidos<input type="number" min="0" step="0.1" value={form.included_km} onChange={e=>change('included_km',e.target.value)}/></label><label>Por km adicional<input type="number" min="0" step="0.01" value={form.per_extra_km} onChange={e=>change('per_extra_km',e.target.value)}/></label><label>Distancia máxima<input type="number" min="0" step="0.1" value={form.maximum_km} onChange={e=>change('maximum_km',e.target.value)}/></label></div>:null}<label>Envío gratuito desde<input type="number" min="0" step="0.01" value={form.free_from} onChange={e=>change('free_from',e.target.value)} placeholder="Opcional"/></label><section className="delivery-simulator"><strong>Simular antes de activar</strong><div className="delivery-price"><label>Subtotal<input type="number" min="0" step="0.01" value={form.simulation_subtotal} onChange={e=>change('simulation_subtotal',e.target.value)}/></label><label>Distancia km<input type="number" min="0" step="0.1" value={form.simulation_distance} onChange={e=>change('simulation_distance',e.target.value)}/></label></div><p>{result.eligible?<>Resultado estimado: <b>{form.currency} {result.total.toFixed(2)}</b></>:'La dirección quedaría fuera de cobertura.'}</p><small>El checkout siempre recalculará la tarifa en el backend.</small></section></fieldset>}
