import React,{useEffect,useState} from 'react';

export default function SupplierNodes({workspace,api,value=[],onChange,days={},onDaysChange,disabled=false}){
 const {request,tenant,company}=workspace;
 const [state,setState]=useState({items:[],loading:true,error:''}),[retry,setRetry]=useState(0);
 useEffect(()=>{
  const abort=new AbortController();let live=true;
  setState({items:[],loading:true,error:''});
  request(api+'/v1/companies/'+encodeURIComponent(company)+'/nodes?status=ACTIVE&limit=100',{
   headers:{'X-Tenant-Id':tenant},signal:abort.signal
  }).then(result=>{
   if(!live)return;
   if(!Array.isArray(result.items)||result.items.some(n=>typeof n.id!=='string'||typeof n.name!=='string'||n.company_id&&n.company_id!==company))throw new Error('invalid_nodes');
   setState({items:result.items,loading:false,error:''});
  }).catch(error=>{if(live&&error.name!=='AbortError')setState({items:[],loading:false,error:error.status===403?'No tienes permiso para consultar los nodos de esta empresa.':'No se pudieron cargar los nodos. Reintenta sin perder lo capturado.'});});
  return()=>{live=false;abort.abort();};
 },[tenant,company,retry]);
 const missing=value.filter(id=>!state.items.some(n=>n.id===id));
 return <fieldset className="panel supplier-fieldset"><legend>Nodos donde opera *</legend>
  <p className="supplier-subtitle">Selecciona al menos un nodo de la empresa activa. Puedes añadir varios sin duplicar al proveedor. Define su día de visita para cada nodo; no se copia la frecuencia global.</p>
  {state.loading?<p role="status">Cargando nodos…</p>:state.error?<p role="alert">{state.error} <button type="button" className="secondary" onClick={()=>setRetry(n=>n+1)}>Reintentar</button></p>:<>
   <label>Nodo<select value="" disabled={disabled} onChange={e=>{if(e.target.value&&!value.includes(e.target.value))onChange([...value,e.target.value]);}}><option value="">Selecciona un nodo para añadirlo</option>{state.items.filter(n=>!value.includes(n.id)).map(n=><option key={n.id} value={n.id}>{n.name}</option>)}</select></label>
   {!state.items.length&&<p>No hay nodos activos disponibles. Debe existir al menos uno antes de guardar.</p>}
   {state.items.length===100&&<p>El directorio actual devuelve hasta 100 nodos. Si falta uno, no guardes una asignación incompleta.</p>}
  </>}
  <ul aria-label="Nodos seleccionados">{value.map(id=><li key={id}>{state.items.find(n=>n.id===id)?.name||'Nodo seleccionado: '+id}<label>Día de visita<select required aria-label={'Día de visita para '+(state.items.find(n=>n.id===id)?.name||id)} disabled={disabled} value={days[id]||''} onChange={e=>onDaysChange({...days,[id]:e.target.value})}><option value="">Selecciona el día</option>{['Lunes','Martes','Miércoles','Jueves','Viernes','Sábado','Domingo'].map((day,index)=><option key={day} value={index+1}>{day}</option>)}</select></label> <button type="button" className="secondary" disabled={disabled} aria-label={'Quitar nodo '+(state.items.find(n=>n.id===id)?.name||id)} onClick={()=>onChange(value.filter(n=>n!==id))}>Quitar</button></li>)}</ul>
  {missing.length>0&&!state.loading&&!state.error&&<p role="alert">Hay nodos seleccionados que no están disponibles en el directorio activo. Revísalos antes de guardar.</p>}
  {!value.length&&<p>Falta seleccionar al menos un nodo.</p>}
 </fieldset>;
}
