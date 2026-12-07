import SupplierNodes from './SupplierNodes.jsx';
import {selectedSupplierNodes,supplierVisitDays} from './supplierNodes.mjs';
import CustomerOverview from './CustomerOverview.jsx';
import SupplierWizardHeader from './SupplierWizardHeader.jsx';
import SupplierFields,{SupplierSummary,emptySupplier,supplierFromParty,supplierPayload} from './SupplierFields.jsx';
import SupplierDirectory from './SupplierDirectory.jsx';
import FinanceIcon from '../../../src/FinanceIcon.jsx';
import React, {useEffect, useRef, useState} from 'react';
const loopbackHost=/^(localhost|127\.0\.0\.1|\[::1\])$/i.test(window.location.hostname);
const API=window.location.origin==='https://finanzas-dev.uonify.com'||loopbackHost?window.location.origin:'https://qx8nmypdhi.execute-api.us-west-1.amazonaws.com';
const messages={400:'Revisa los campos de la solicitud.',401:'Tu sesión ha caducado.',403:'Acceso denegado.',404:'El tercero no está disponible en esta empresa.',409:'Conflicto: la versión o el contenido ya cambió. Recarga el detalle antes de volver a editar.',503:'El servicio no está disponible. Puedes volver a intentarlo.'};
export default function Parties({workspace,capacity,path,navigate}) {
  const {tenant,company,context,request,denied}=workspace;
  const canWrite=context.permissions.includes('administration.parties.write');
  const label=capacity==='clientes'?'Clientes':'Proveedores';
  const base='/modulos/finanzas/administracion/'+capacity;
  const tail=path.slice(base.length).split('/').filter(Boolean), id=tail[0] && tail[0]!=='nuevo'?tail[0]:null;
  const create=tail[0]==='nuevo',edit=tail[1]==='editar';
  const [data,setData]=useState(null),[loading,setLoading]=useState(true),[error,setError]=useState(''),[saved,setSaved]=useState('');
  const [cursor,setCursor]=useState(''),[pages,setPages]=useState([]),[reload,setReload]=useState(0);
  const [code,setCode]=useState(''),[name,setName]=useState(''),[existing,setExisting]=useState(''),[busy,setBusy]=useState(false);
  const [supplier,setSupplier]=useState(emptySupplier);
  const [supplierStep,setSupplierStep]=useState(0);
  const supplierWizard=create&&(capacity==='proveedores'||capacity==='clientes');
  const newSupplier=create&&capacity==='proveedores';
  const [proposedCode,setProposedCode]=useState(null);
  const automaticSupplierCode=newSupplier&&proposedCode!==false;
  const key=useRef(null), active=useRef(true), local=useRef(0);
  useEffect(()=>{active.current=true;return()=>{active.current=false;local.current++;};},[]);
  const endpoint=API+'/v1/administration/'+capacity;
  const headers={'X-MasterERP-Tenant-Id':tenant};
  useEffect(()=>{
    setProposedCode(null);
    if(!newSupplier||!canWrite)return;
    let live=true;
    const query=new URLSearchParams({company_id:company,proponer_codigo:'1'});
    request(endpoint+'?'+query,{headers}).then(result=>{
      if(live)setProposedCode(result.data?.codigo||'Se asignará al guardar');
    }).catch(error=>{
      if(live)setProposedCode(error.status===400?false:'Se asignará al guardar');
    });
    return()=>{live=false;};
  },[newSupplier,canWrite,endpoint,tenant,company]);
  useEffect(()=>{
    let live=true;setError('');setSaved('');setData(null);setCode('');setName('');setExisting('');setSupplier(emptySupplier());setSupplierStep(0);key.current=null;
    if(create){setLoading(false);return()=>{live=false;};}
    setLoading(true);
    const query=new URLSearchParams({company_id:company,limit:'10',...(cursor?{after:cursor}:{})});
    request(endpoint+(id?'/'+encodeURIComponent(id):'')+'?'+query,{headers}).then(result=>{
      if(!live)return;
      const rows=id?[result.data]:result.data?.items;
      if(!Array.isArray(rows)||rows.some(x=>!x||typeof x.id!=='string'||typeof x.codigo!=='string'||typeof x.nombre!=='string'||!Array.isArray(x.roles)))throw new Error('invalid_response');
      setData(result.data);if(id){setCode(result.data.codigo);setName(result.data.nombre);setSupplier(supplierFromParty(result.data));}
    }).catch(e=>{if(live && e.name!=='AbortError'){setError(messages[e.status]||'No se pudo cargar. Vuelve a intentarlo.');if(e.status===403)denied();}})
      .finally(()=>{if(live)setLoading(false);});
    return()=>{live=false;};
  },[path,cursor,reload,tenant,company]);
  const send=async(event,attach=false)=>{
    event?.preventDefault();if(busy || !canWrite)return;
    const stamp=++local.current;setBusy(true);setError('');setSaved('');
    const linking=attach;
    const body={company_id:company,...(linking?{tercero_id:data.id}:create&&existing?{tercero_id:existing}:{...(!automaticSupplierCode?{codigo:code.trim()}:{}),nombre:name.trim(),...(!create?{version:data.version}:{})})};
    if(!linking&&!existing){
      if(Boolean(supplier.values.descuento_pronto_pago)!==Boolean(supplier.values.plazo_pronto_pago_dias)){setBusy(false);setError('Indica juntos el descuento por pronto pago y su plazo.');return;}
      try { const details=supplierPayload(supplier);if(capacity==='clientes')delete details.condiciones.tipo_suministro;Object.assign(body,details,...(!create?[{profile_version:data.profile_version,catalog_version:data.catalog_version}]:[])); }
      catch(error){setBusy(false);setError(error.message);return;}
    }
    const target=attach?(capacity==='clientes'?'proveedores':'clientes'):capacity;
    if(target==='proveedores'){
      if(!supplier.nodeIds?.length){setBusy(false);setError('Selecciona al menos un nodo de la empresa activa.');return;}
      try{body.nodo_ids=selectedSupplierNodes(supplier.nodeIds);body.dias_visita=supplierVisitDays(supplier.nodeIds,supplier.nodeDays);}catch(error){setBusy(false);setError(error.message);return;}
      if(!create&&!attach)body.nodos_version=data.nodos_version;
    }
    const fingerprint=JSON.stringify(body);
    const newRecord=create||linking;
    try {
      if(newRecord && (!key.current || key.current.fingerprint!==fingerprint || key.current.target!==target))key.current={fingerprint,target,value:crypto.randomUUID()};
      const result=await request(API+'/v1/administration/'+target+(!newRecord?'/'+data.id:''),{
        method:newRecord?'POST':'PATCH',headers:{...headers,'Content-Type':'application/json',...(newRecord?{'Idempotency-Key':key.current.value}:{})},body:fingerprint});
      if(!active.current||stamp!==local.current)return;
      key.current=null;
      if(attach){setData(result.data);setSaved('Rol añadido al mismo tercero.');}
      else navigate(base+'/'+result.data.id);
    } catch(e){if(active.current && stamp===local.current && e.name!=='AbortError'){setError(messages[e.status]||'No se pudo confirmar la operación. Reintenta el mismo contenido para conservar la clave de idempotencia.');if(e.status===403)denied();}}
    finally{if(active.current && stamp===local.current)setBusy(false);}
  };
  const saveSupplierVisit=async(days,firstVisit)=>{
    if(!canWrite||capacity!=='proveedores'||!id)throw new Error('No tienes permiso para cambiar esta frecuencia.');
    await request(endpoint+'/'+encodeURIComponent(id),{method:'PATCH',headers:{...headers,'Content-Type':'application/json'},body:JSON.stringify({company_id:company,patron_visita_dias:days,fecha_primera_visita:firstVisit})});
    setReload(value=>value+1);
  };
  if(loading)return <p role="status">Cargando {label.toLowerCase()}…</p>;
  const supplierListing=capacity==='proveedores'&&!id&&!create;
  const identityFields=<><label>{automaticSupplierCode?'Código interno propuesto':capacity==='proveedores'?'Código interno':'Código'}<input name="codigo" disabled={automaticSupplierCode} required={!automaticSupplierCode} maxLength={80} value={automaticSupplierCode?(proposedCode||'Consultando…'):code} onChange={e=>setCode(e.target.value)}/></label><label>{capacity==='proveedores'?'Razón social o nombre':'Nombre'}<input name="nombre" required maxLength={200} value={name} onChange={e=>setName(e.target.value)}/></label></>;
  return <section className={capacity==='clientes'?'customer-view':supplierListing?'supplier-directory':undefined} aria-labelledby="parties-title">
    <div className="page-heading"><div>{supplierListing?<nav className="supplier-breadcrumb" aria-label="Ruta de navegación"><a href="/" onClick={event=>{if(!event.ctrlKey&&!event.metaKey&&!event.shiftKey&&!event.altKey){event.preventDefault();navigate('/modulos/finanzas');}}}>Finanzas</a><span>/</span><span>Administración</span><span>/</span><span className="current">Gestión de compras</span></nav>:<p className="eyebrow">Finanzas / Administración</p>}<h1 id="parties-title">{create?(capacity==='proveedores'?'Crear proveedor':'Crear cliente'):id?(edit?(capacity==='clientes'?'Editar cliente':'Editar tercero'):data?.nombre||'Detalle'):label}</h1>{supplierListing&&<p className="supplier-subtitle">Maestro compartido con Ecommerce. Las condiciones dependen de la empresa; el día de visita se define por proveedor y nodo.</p>}</div>
      {!id&&!create&&canWrite&&<button className={supplierListing?'supplier-create':undefined} onClick={()=>navigate(base+'/nuevo')}>{supplierListing&&<FinanceIcon name="plus"/>}Crear {capacity==='clientes'?'cliente':'proveedor'}</button>}
    </div>
    {error&&<div className="notice error" role="alert">{error} <button className="secondary" onClick={()=>setReload(x=>x+1)}>Recargar datos</button></div>}
    {saved&&<p role="status">{saved}</p>}
    {(create||edit)&&canWrite&&(!edit||capacity!=='proveedores'||data?.company_linked)&&<form className={'supplier-form'+(supplierWizard?' supplier-create-wizard':'')+(capacity==='clientes'?' customer-form':'')} onInvalid={event=>{const field=event.target;const label=field.labels?.[0]?.textContent.trim();setError(label?label+" — "+field.validationMessage:field.validationMessage);}} onSubmit={event=>{if(supplierWizard&&supplierStep<2){event.preventDefault();if(capacity==='proveedores'&&supplierStep===0&&!supplier.nodeIds?.length){setError('Selecciona al menos un nodo de la empresa activa.');return;}setError("");setSupplierStep(step=>step+1);}else send(event);}}>
      {supplierWizard&&<SupplierWizardHeader step={supplierStep} variant={capacity==='clientes'?'cliente':'proveedor'}/>}

      {!existing&&(!supplierWizard||supplierStep===0)&&(supplierWizard||capacity==='clientes'?<div className="supplier-fields supplier-wizard-identity">{identityFields}</div>:identityFields)}
      {capacity==='proveedores'&&(!supplierWizard||supplierStep===0)&&<SupplierNodes workspace={workspace} api={API} value={supplier.nodeIds||[]} onChange={nodeIds=>setSupplier(d=>({...d,nodeIds}))} days={supplier.nodeDays||{}} onDaysChange={nodeDays=>setSupplier(d=>({...d,nodeDays}))} disabled={busy}/>}
      {!existing&&<SupplierFields draft={supplier} onChange={setSupplier} role={capacity==='clientes'?'cliente':'proveedor'} step={supplierWizard?supplierStep:undefined}/>}
      {create&&(!supplierWizard||supplierStep===0)&&<details className="panel"><summary>Usar una ficha existente (opcional)</summary><p>Vincula su identificador para reutilizar la misma ficha, sin duplicarla.</p><label>Identificador de la ficha existente<input name="tercero_id" value={existing} onChange={e=>setExisting(e.target.value)} pattern="[0-9a-fA-F-]{36}" placeholder="Reutiliza el maestro sin duplicarlo"/></label></details>}
      {supplierWizard&&existing&&supplierStep>0&&<div className="panel"><p>Se vinculará la ficha existente. Sus datos se conservan; podrás consultarlos después de crear el vínculo.</p></div>}
      {supplierWizard&&supplierStep===2&&<section className="panel supplier-wizard-review" aria-label="Resumen del proveedor"><h3>Antes de crear {capacity==='clientes'?'el cliente':'el proveedor'}</h3><dl><dt>{existing?'Ficha existente':capacity==='clientes'?'Cliente':'Proveedor'}</dt><dd>{existing||name}</dd>{!existing&&<><dt>{automaticSupplierCode?'Código interno propuesto':'Código interno'}</dt><dd>{automaticSupplierCode?(proposedCode||'Consultando…'):code}</dd><dt>Contactos</dt><dd>{supplier.contacts.filter(contact=>Object.values(contact).some(value=>String(value).trim())).length} · {supplier.principal>=0?'Principal seleccionado':'Sin principal'}</dd></>}</dl><p>Puedes volver a los pasos anteriores para revisar los datos. No se guardará nada hasta confirmar la creación.</p></section>}
      {edit&&data&&<p>Versión {data.version}. Los cambios del maestro afectan a sus perfiles vinculados.</p>}
      <div className={supplierWizard?'actions supplier-wizard-actions':'actions'}>{supplierWizard&&supplierStep>0&&<button type="button" className="secondary" disabled={busy} onClick={()=>setSupplierStep(step=>step-1)}>Anterior</button>}<button disabled={busy||(newSupplier&&proposedCode===null&&!existing)}>{busy?'Guardando…':supplierWizard?(supplierStep<2?'Continuar':capacity==='clientes'?'Crear cliente':'Crear proveedor'):'Guardar'}</button><button type="button" className="secondary" disabled={busy} onClick={()=>navigate(id?base+'/'+id:base)}>Cancelar</button></div>
    </form>}
    {(edit&&capacity==='proveedores'&&data&&!data.company_linked)&&<p className="notice" role="status">Vincula este proveedor a la empresa antes de editar sus condiciones comerciales.</p>}
    {(create||edit)&&!canWrite&&<p className="notice" role="alert">No tienes permiso para modificar terceros.</p>}
    {id&&!edit&&data&&capacity==='proveedores'&&<div className="panel detail supplier-profile"><div className="supplier-profile-heading"><div><p className="eyebrow">Ficha del proveedor</p><h2>{data.nombre}</h2><p className="supplier-profile-code">Código <strong>{data.codigo}</strong></p></div></div>
      <div className="actions"><button className="secondary" onClick={()=>navigate(base)}>Volver al listado</button>{canWrite&&data.company_linked!==false&&<button onClick={()=>navigate(base+'/'+id+'/editar')}>Editar ficha</button>}
      </div></div>}
    {id&&!edit&&data&&capacity==='clientes'&&canWrite&&!data.roles.includes('proveedor')&&<SupplierNodes workspace={workspace} api={API} value={supplier.nodeIds||[]} onChange={nodeIds=>setSupplier(d=>({...d,nodeIds}))} days={supplier.nodeDays||{}} onDaysChange={nodeDays=>setSupplier(d=>({...d,nodeDays}))} disabled={busy}/>}
    {id&&!edit&&data&&capacity==='clientes'&&<div className="panel detail"><dl><dt>Código</dt><dd>{data.codigo}</dd><dt>Nombre</dt><dd>{data.nombre}</dd><dt>Roles en esta empresa</dt><dd>{data.roles.join(', ')||'—'}</dd><dt>Versión</dt><dd>{data.version}</dd></dl><div className="actions"><button className="secondary" onClick={()=>navigate(base)}>Volver al listado</button>{canWrite&&<button onClick={()=>navigate(base+'/'+id+'/editar')}>Editar</button>}{canWrite&&!data.roles.includes('proveedor')&&<button className="secondary" disabled={busy} onClick={()=>send(null,true)}>Añadir rol proveedor</button>}</div></div>}
    {capacity==='clientes'&&id&&!edit&&data&&<CustomerOverview data={data}/>}
    {capacity==='proveedores'&&id&&!edit&&data&&<section className="panel"><h2>Nodos donde opera</h2>{data.nodos?.length?<ul>{data.nodos.map(n=><li key={n.id}>{n.nombre||n.id} · {n.dia_visita?['Lunes','Martes','Miércoles','Jueves','Viernes','Sábado','Domingo'][n.dia_visita-1]:'Día de visita sin definir'}</li>)}</ul>:<p>Sin asignaciones registradas. Edita la ficha para seleccionar al menos un nodo; no equivale a todos los nodos.</p>}</section>}
    {capacity==='proveedores'&&id&&!edit&&data&&<SupplierSummary data={data} editable={canWrite} onSaveVisit={saveSupplierVisit}/>}
    {supplierListing&&data&&<SupplierDirectory {...{data,workspace,base,navigate,reload,endpoint}} hasPrevious={pages.length>0} onPrevious={()=>{setCursor(pages[pages.length-1]);setPages(p=>p.slice(0,-1));}} onNext={()=>{setPages(p=>[...p,cursor]);setCursor(data.next_cursor);}}/>}
    {capacity==='clientes'&&!id&&!create&&data&&<SupplierDirectory plural="clientes" {...{data,workspace,base,navigate,reload,endpoint}} hasPrevious={pages.length>0} onPrevious={()=>{setCursor(pages[pages.length-1]);setPages(p=>p.slice(0,-1));}} onNext={()=>{setPages(p=>[...p,cursor]);setCursor(data.next_cursor);}}/>}
  </section>;
}
