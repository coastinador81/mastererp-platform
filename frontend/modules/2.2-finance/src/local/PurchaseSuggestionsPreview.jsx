import React,{useEffect,useState} from 'react';
import PurchaseSuggestionForm from './PurchaseSuggestionForm.jsx';
import {SuggestionLines} from './SuggestionProductsStep.jsx';
import {displayCost,suggestionTotals,decimal} from './suggestionCatalog.mjs';
import {readCurrentUsdVesRate} from './suggestionApi.mjs';
import SuggestionEditProducts from './SuggestionEditProducts.jsx';
import ActionDialog from '../../../../shared/dialog/ActionDialog.jsx';

const isChief=s=>s?.originRole==='jefe_compras'&&s?.generationSource==='manual';
const canEdit=s=>s&&s.editable!==false&&s.status!=='cancelada'&&(!s.orderId||isChief(s)&&s.editable===true);
const referenceOf=s=>s.reference||s.id;
const originOf=s=>s.originRole==='operador_nodo'?'Operador de nodo':s.originRole==='jefe_compras'?'Jefe de compras':'Sin especificar';
const dateOf=s=>s.date||s.createdAt?.slice(0,10)||'';
const dateLabel=s=>{const value=dateOf(s);if(!value)return 'Sin fecha';const [y,m,d]=value.split('-').map(Number);return new Intl.DateTimeFormat('es-VE').format(new Date(y,m-1,d));};
const estimate=s=>{const totals=suggestionTotals(s.lines||[]);return (totals.groups.map(g=>displayCost(g.total,g.currency)).join(' / ')||'Sin estimar')+(totals.missing?' · parcial':'');};

export default function PurchaseSuggestionsPreview({suggestions=[],onCreate,onSave,onDelete,onUpdate,onApprove,serviceError='',loading=false}){
 const readId=()=>{const q=new URLSearchParams(location.search);return q.get('accion')==='crear'?'__crear__':q.get('sugerencia')||q.get('sugerencia_demo');};
 const [node,setNode]=useState(''),[status,setStatus]=useState(''),[id,setId]=useState(readId);
 const [deleting,setDeleting]=useState(null),[error,setError]=useState(''),[busy,setBusy]=useState(false),[quantities,setQuantities]=useState({});
 const [approving,setApproving]=useState(null),[editing,setEditing]=useState(false),[approvalRate,setApprovalRate]=useState(''),[approvalRateDate,setApprovalRateDate]=useState(''),[approvalRateSource,setApprovalRateSource]=useState('BCV'),[rateLoading,setRateLoading]=useState(false);
 const review=suggestions.find(s=>s.id===id);
 useEffect(()=>{const back=()=>{setId(readId());setEditing(false);setError('');};window.addEventListener('popstate',back);return()=>window.removeEventListener('popstate',back);},[]);
 useEffect(()=>{setQuantities(Object.fromEntries((review?.lines||[]).map(l=>[l.id,String(l.quantity)])));},[id,review]);
 const open=next=>{const url=new URL(location.href);for(const key of ['accion','sugerencia','sugerencia_demo'])url.searchParams.delete(key);if(next==='__crear__')url.searchParams.set('accion','crear');else if(next)url.searchParams.set('sugerencia',next);history.pushState({},'',url);setId(next);setEditing(false);setError('');};
 const stateOf=s=>s.orderId?'Aprobada':s.status==='cancelada'?'Cancelada':'Pendiente de aprobación';
 const nodes=[...new Map(suggestions.map(s=>[s.node,{id:s.node,name:s.nodeName}])).values()];
 const visible=suggestions.filter(s=>(!node||s.node===node)&&(status?stateOf(s)===status:s.status!=='cancelada'));
 const rowClick=(event,s)=>{if(event.button!==0||event.ctrlKey||event.metaKey||event.shiftKey||event.altKey||event.target.closest('a,button,input,select,textarea')||getSelection()?.toString())return;open(s.id);};
 const remove=async()=>{setBusy(true);setError('');try{await onDelete(deleting);if(id===deleting.id)open(null);setDeleting(null);}catch{setError('No se pudo eliminar. La sugerencia se conserva.');}finally{setBusy(false);}};
 const adjusted=(review?.lines||[]).map(l=>({...l,quantity:quantities[l.id]??String(l.quantity)}));
 const dirty=adjusted.some((l,i)=>String(l.quantity)!==String(review?.lines?.[i]?.quantity));
 const totals=suggestionTotals(adjusted),singleCurrency=totals.groups.length===1&&totals.missing===0;
 const valid=adjusted.length>0&&adjusted.every(l=>decimal(l.quantity)!==null&&Number(l.quantity)>0&&Number(l.quantity)<=1000000);
 const approvalTotals=approving?suggestionTotals(approving.lines||[]):null,approvalCurrency=approvalTotals?.groups.length===1?approvalTotals.groups[0].currency:'',foreignUsd=approvalCurrency==='USD'&&approving?.baseCurrency!=='USD';
 const approvalProblem=foreignUsd&&(!/^\d+(?:\.\d{1,12})?$/.test(approvalRate)||Number(approvalRate)<=0||!approvalRateDate||!approvalRateSource.trim())?'Completa la tasa de cambio, la fecha y la fuente para habilitar la aprobación en USD.':'';
 const save=async()=>{if(!valid){setError('Revisa las cantidades antes de guardar.');return;}setBusy(true);try{await onUpdate({...review,lines:adjusted,totals:suggestionTotals(adjusted),updatedAt:new Date().toISOString()});setError('');}catch(e){setError(e.message||'No se pudieron guardar los ajustes.');}finally{setBusy(false);}};
 const persist=async()=>{setBusy(true);setError('');try{const saved=await onSave(review);open(saved.id);}catch(e){setError(e.message||'No se pudo guardar. El borrador se conserva.');}finally{setBusy(false);}};
 const approve=async row=>{if(!row||row.localOnly||row.orderId||row.status==='cancelada'||busy||!onApprove||approvalProblem)return;
  const amounts=suggestionTotals(row.lines||[]);
  if(amounts.missing||amounts.groups.length!==1){setApproving(null);setError('Revisa los costos y la moneda antes de aprobar.');return;}
  setBusy(true);setError('');try{await onApprove(row,foreignUsd?{tipo_cambio:approvalRate,cambio_fecha:approvalRateDate,cambio_fuente:approvalRateSource.trim()}:{ });setApproving(null);}catch(e){setApproving(null);setError(e.message||'No se pudo aprobar. No se confirma ninguna orden.');}finally{setBusy(false);}
 };
 const requestApproval=row=>{setError('');setApproving(row);setApprovalRate('');setApprovalRateDate(new Date().toISOString().slice(0,10));setApprovalRateSource('BCV');if(row?.baseCurrency!=='USD'&&suggestionTotals(row.lines||[]).groups[0]?.currency==='USD'){setRateLoading(true);readCurrentUsdVesRate().then(rate=>{if(Number(rate?.rate)>0){setApprovalRate(String(rate.rate));setApprovalRateDate(rate.effectiveDate||new Date().toISOString().slice(0,10));setApprovalRateSource(rate.source||'BCV');}}).catch(()=>{}).finally(()=>setRateLoading(false));}};
 if(id==='__crear__')return <PurchaseSuggestionForm onCancel={()=>open(null)} onCreate={async row=>{const saved=await onSave(row);setNode('');setStatus('');open(saved.id);}}/>;
 if(id&&!review)return <section><h1>{loading?'Cargando sugerencia…':'Sugerencia no disponible'}</h1><p role="status">{serviceError||(!loading?'No se encontró el registro. Los borradores locales se pierden al recargar.':'Consultando la base de datos…')}</p><button onClick={()=>open(null)}>Volver a sugerencias</button></section>;
 return <section className="purchase-summary" aria-labelledby="purchase-suggestions-title">
  <p className="purchase-summary-breadcrumb">Finanzas <span>/</span> Administración <span>/</span> Gestión de compras</p>
  <header className="purchase-summary-heading"><div>{review&&<button className="secondary" onClick={()=>open(null)}>← Volver a sugerencias</button>}<h1 id="purchase-suggestions-title">{review?'Compra sugerida · '+referenceOf(review):'Sugerencias de compras'}</h1><p>Necesidades de compra y propuestas para decisión del responsable.</p></div>{!review&&<button type="button" onClick={()=>open('__crear__')}>Crear sugerencia</button>}</header>
  {serviceError&&<p className="notice" role="status">{serviceError}</p>}
  {error&&<p className="notice error" role="alert">{error}</p>}
  {!review?<>
   <form className="purchase-summary-filters" onSubmit={e=>e.preventDefault()}><label>Nodo<select value={node} onChange={e=>setNode(e.target.value)}><option value="">Todos los nodos</option>{nodes.map(n=><option key={n.id} value={n.id}>{n.name}</option>)}</select></label><label>Estado<select value={status} onChange={e=>setStatus(e.target.value)}><option value="">Pendientes y aprobadas</option>{['Pendiente de aprobación','Aprobada','Cancelada'].map(s=><option key={s}>{s}</option>)}</select></label></form>
   <p role="status">{loading?'Consultando sugerencias…':serviceError&&!visible.length?'Listado no disponible':visible.length+' sugerencias'}</p>
   <div className="panel"><div className="table-scroll"><table><thead><tr>{['Sugerencia','Fecha','Nodo','Proveedor','Productos','Origen','Responsable','Estimado','Estado','Acciones'].map(label=><th scope="col" key={label}>{label}</th>)}</tr></thead><tbody>{visible.map(s=><tr key={s.id} className="demo-purchase-row" onClick={e=>rowClick(e,s)}>
    <td><a href={'/?vista=sugerencias-compras&sugerencia='+s.id} onClick={e=>{if(!e.ctrlKey&&!e.metaKey&&!e.shiftKey&&!e.altKey){e.preventDefault();open(s.id);}}}>{referenceOf(s)}</a></td><td>{dateLabel(s)}</td><td>{s.nodeName}</td><td>{s.supplier}</td><td>{s.lines?.length===1?s.lines[0].name:s.lines?.length+' productos'}</td><td>{originOf(s)}{s.generationSource==='sistema_inventario'&&<small className="demo-review-time">Generada por Inventario</small>}</td><td>{s.responsibleName||'Sin asignar'}</td><td>{estimate(s)}</td><td>{stateOf(s)}{s.localOnly&&<small className="demo-review-time">Borrador local</small>}</td><td><div className="actions"><button type="button" disabled={busy||s.localOnly||Boolean(s.orderId)||s.status==='cancelada'||!onApprove} onClick={()=>requestApproval(s)} aria-label={'Aprobar orden '+referenceOf(s)}>Aprobar orden</button>{isChief(s)&&canEdit(s)&&<button type="button" className="secondary" disabled={busy} onClick={()=>{open(s.id);setEditing(true);}}>Editar</button>}<button type="button" className="secondary" disabled={busy||Boolean(s.orderId)||s.status==='cancelada'} onClick={()=>setDeleting(s)} aria-label={'Eliminar '+referenceOf(s)}>Eliminar</button></div></td>
   </tr>)}{!visible.length&&<tr><td colSpan={10} className="empty">{loading?'Cargando registros…':serviceError?'No se pudo consultar el listado. Revisa el aviso anterior.':'No hay sugerencias. Puedes crear una desde Finanzas; la conexión con Inventario está pendiente.'}</td></tr>}</tbody></table></div></div>
  </>:<>
   <section className="panel"><h2>Detalle de la propuesta</h2><dl className="demo-purchase-fields">{[['Fecha',dateLabel(review)],['Nodo de destino',review.nodeName],['Proveedor',review.supplier],['Origen',originOf(review)],['Responsable',review.responsibleName||'Sin asignar']].map(([label,value])=><div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl><p>{review.reason}</p>
    {editing&&<SuggestionEditProducts key={review.id+':'+review.version} suggestion={{...review,lines:adjusted}} onCancel={()=>setEditing(false)} onSave={async row=>{await onUpdate(row);setEditing(false);}}/>}
    <SuggestionLines lines={adjusted} showProposals onQuantity={canEdit(review)&&!editing?(productId,value)=>setQuantities(old=>({...old,[productId]:value})):undefined}/>
    <p className="purchase-summary-footnote">La propuesta del sistema y la del operador se conservan por separado. «Sin propuesta» significa que no se ha recibido una recomendación; no equivale a cero.</p>
    {isChief(review)&&canEdit(review)&&!editing&&<button type="button" className="secondary" disabled={busy} onClick={()=>setEditing(true)}>Editar productos</button>}
    {canEdit(review)&&!editing&&<button type="button" className="secondary" disabled={!valid||busy||!dirty} onClick={save}>{review.localOnly?'Guardar ajustes locales':'Guardar ajustes'}</button>}
   </section>
   <section className="panel" aria-label="Acciones de la sugerencia">{review.orderId&&<p role="status">Aprobación confirmada. <a href={'/?vista=ordenes-compra&datos=reales&id='+encodeURIComponent(review.orderId)}>Abrir orden de compra</a></p>}
    {review.localOnly&&<p className="notice">Guarda primero la sugerencia en la base de datos. Solo una respuesta confirmada del servidor permitirá aprobarla y crear su orden.</p>}
    {!singleCurrency&&<p role="status">Para aprobar, todos los productos deben tener costo conocido y la misma moneda. Separa las propuestas en monedas distintas.</p>}
        {dirty&&<p role="status">Guarda los ajustes antes de aprobar la compra.</p>}<div className="actions">{review.localOnly&&<button type="button" disabled={busy||!valid||!onSave} onClick={persist}>Guardar sugerencia en base de datos</button>}<button type="button" disabled={busy||Boolean(review.orderId)||review.status==='cancelada'||review.localOnly||dirty||!valid||!singleCurrency||!onApprove} onClick={()=>requestApproval(review)}>Aprobar orden</button><button type="button" className="secondary" disabled={busy||Boolean(review.orderId)} onClick={()=>setDeleting(review)}>Eliminar sugerencia</button></div>
   </section>
  </>}
  <ActionDialog open={Boolean(approving)} title="Aprobar orden" description={'Se aprobará '+(approving?referenceOf(approving):'la sugerencia')+' y se creará su orden de compra conservando los precios en '+(approvalCurrency||'la moneda de los productos')+'. El estado se guardará en la base de datos.'} confirmLabel="Aprobar orden" confirmDisabled={Boolean(approvalProblem)} busy={busy} onCancel={()=>setApproving(null)} onConfirm={()=>approve(approving)}>
   {approvalProblem&&<p className="notice error" role="alert">{approvalProblem}</p>}
   {foreignUsd&&<div className="purchase-approval-rate"><p>La orden y sus precios quedan en USD. La tasa se registra solo para el equivalente contable en VES.</p><label>Tasa BCV (VES por 1 USD)<input inputMode="decimal" value={approvalRate} onChange={e=>setApprovalRate(e.target.value.replace(',','.'))} placeholder={rateLoading?'Consultando BCV…':'Ej. 500,00'} required/></label><label>Fecha de la tasa<input type="date" value={approvalRateDate} onChange={e=>setApprovalRateDate(e.target.value)} required/></label><label>Fuente de la tasa<input value={approvalRateSource} onChange={e=>setApprovalRateSource(e.target.value)} maxLength={120} required/></label></div>}
  </ActionDialog>
  <ActionDialog open={Boolean(deleting)} title="Eliminar sugerencia" description={deleting?.localOnly?'Se eliminará este borrador local. No se modifica ninguna orden ni dato guardado en el servidor.':'Se cancelará la sugerencia conservando su trazabilidad. Las órdenes existentes no se eliminan.'} confirmLabel="Eliminar sugerencia" busy={busy} onCancel={()=>setDeleting(null)} onConfirm={remove}/>
  <p className="purchase-summary-footnote">Los borradores locales viven solo en esta sesión. Al recargar se pierden. No modifican stock ni generan deuda.</p>
 </section>;
}
