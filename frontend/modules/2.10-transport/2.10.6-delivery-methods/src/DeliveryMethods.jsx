import React, {useCallback, useEffect, useState} from 'react';
import '../../../2.3-ecommerce/2.3.4-catalog/src/catalog.css';
import './deliveryMethods.css';

const labels={PICKUP:'Retiro en tienda',OWN_DELIVERY:'Delivery propio',EXTERNAL_CARRIER:'Transportista externo'};
const empty={type:'PICKUP',name:'',description:'',node_ids:[],base_fee:'0',free_from:'',priority:'100'};

const call=(runtime,path,options={})=>runtime.request(runtime.api+path,{...options,headers:{'X-Tenant-Id':runtime.tenant,'Content-Type':'application/json',...(options.headers||{})}});

export default function DeliveryMethods({runtime}){
 const [items,setItems]=useState([]),[nodes,setNodes]=useState([]),[form,setForm]=useState(empty);
 const [loading,setLoading]=useState(true),[saving,setSaving]=useState(false),[error,setError]=useState(''),[notice,setNotice]=useState('');
 const base=`/v1/companies/${runtime.company}`;
 const load=useCallback(async()=>{
  setLoading(true);setError('');
  try{
   const [methods,nodeData]=await Promise.all([call(runtime,`${base}/delivery-methods?limit=100`),call(runtime,`${base}/nodes?limit=101`)]);
   setItems(methods.items||[]);setNodes(nodeData.items||nodeData||[]);
  }catch(e){setError(e?.message||'No fue posible cargar los métodos de entrega.');}
  finally{setLoading(false);}
 },[runtime,base]);
 useEffect(()=>{load();},[load]);
 const change=(key,value)=>setForm(current=>({...current,[key]:value}));
 const toggleNode=id=>change('node_ids',form.node_ids.includes(id)?form.node_ids.filter(value=>value!==id):[...form.node_ids,id]);
 async function create(event){
  event.preventDefault();setSaving(true);setError('');setNotice('');
  const rule={kind:'FIXED',base_fee:Number(form.base_fee||0)};
  if(form.free_from!=='')rule.free_from=Number(form.free_from);
  try{
   await call(runtime,`${base}/delivery-methods`,{method:'POST',headers:{'Idempotency-Key':crypto.randomUUID()},body:JSON.stringify({type:form.type,name:form.name.trim(),description:form.description.trim()||null,configuration:{node_ids:form.node_ids,pricing_rules:[rule]}})});
   setForm(empty);setNotice('Método de entrega creado. Actívalo cuando su configuración esté validada.');await load();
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
  <header className="cat-heading"><div><nav>Transporte / Configuración</nav><h1>Métodos de entrega</h1><p>Define cómo recibe sus pedidos el cliente en cada empresa y nodo.</p></div></header>
  <section className="delivery-guide" aria-label="Flujo recomendado"><strong>Configuración guiada</strong><ol><li>Crea el método</li><li>Asigna nodos</li><li>Define la tarifa</li><li>Valida y activa</li></ol><p>Los métodos nuevos permanecen inactivos para evitar ofrecer una entrega incompleta en la tienda.</p></section>
  {error?<div className="notice error" role="alert">{error}</div>:null}{notice?<div className="notice" role="status">{notice}</div>:null}
  <div className="delivery-layout">
   <section className="cat-surface"><div className="delivery-title"><div><h2>Métodos configurados</h2><p>{items.length} en esta empresa</p></div><button onClick={load} disabled={loading}>Actualizar</button></div>
    {loading?<p role="status">Cargando métodos…</p>:items.length?<div className="delivery-list">{items.map(item=><article key={item.id}>
     <div><span className={`delivery-type ${item.active?'active':''}`}>{labels[item.type]||item.type}</span><h3>{item.name}</h3><p>{item.description||'Sin descripción'}</p><small>{(item.configuration?.node_ids||[]).length} nodos · Prioridad {item.priority}</small></div>
     <button className={item.active?'secondary':'primary'} disabled={saving} onClick={()=>toggle(item)}>{item.active?'Pausar':'Activar'}</button>
    </article>)}</div>:<div className="cat-empty"><h2>Aún no hay métodos de entrega</h2><p>Crea Retiro en tienda o Delivery propio para comenzar.</p></div>}
   </section>
   <form className="cat-surface delivery-form" onSubmit={create}><h2>Nuevo método</h2><p>Completa lo esencial. Las reglas avanzadas se incorporarán sin duplicar la lógica del checkout.</p>
    <label>Tipo<select value={form.type} onChange={e=>change('type',e.target.value)}>{Object.entries(labels).map(([value,label])=><option key={value} value={value}>{label}</option>)}</select></label>
    <label>Nombre<input required minLength="2" maxLength="120" value={form.name} onChange={e=>change('name',e.target.value)} placeholder="Ej. Retiro en sede principal"/></label>
    <label>Descripción<textarea value={form.description} onChange={e=>change('description',e.target.value)} placeholder="Tiempo estimado y condiciones visibles para administración"/></label>
    <fieldset><legend>Nodos disponibles</legend>{nodes.length?nodes.map(node=><label className="node-option" key={node.id}><input type="checkbox" checked={form.node_ids.includes(node.id)} onChange={()=>toggleNode(node.id)}/><span>{node.name}<small>{node.status}</small></span></label>):<p>No hay nodos operativos para asignar.</p>}</fieldset>
    <div className="delivery-price"><label>Tarifa base<input type="number" min="0" step="0.01" value={form.base_fee} onChange={e=>change('base_fee',e.target.value)}/></label><label>Gratis desde<input type="number" min="0" step="0.01" value={form.free_from} onChange={e=>change('free_from',e.target.value)} placeholder="Opcional"/></label></div>
    <button className="primary" disabled={saving||!form.name.trim()}>{saving?'Guardando…':'Crear método inactivo'}</button>
   </form>
  </div>
 </div>;
}
