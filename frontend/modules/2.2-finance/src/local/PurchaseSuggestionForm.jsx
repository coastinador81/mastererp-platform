import React,{useEffect,useRef,useState} from 'react';
import useSuggestionNodes from './useSuggestionNodes.jsx';
import useSuggestionCatalog from './useSuggestionCatalog.jsx';
import SuggestionProductsStep,{SuggestionTotals} from './SuggestionProductsStep.jsx';
import {displayCost,lineCost,suggestionTotals} from './suggestionCatalog.mjs';
import '../../2.2.1-administration/screens/parties/supplierWizard.css';
import './purchaseSuggestionForm.css';

const steps=['Destino y necesidad','Proveedor y productos','Revisión'];
const now=new Date(),today=[now.getFullYear(),String(now.getMonth()+1).padStart(2,'0'),String(now.getDate()).padStart(2,'0')].join('-');
const initial={date:today,originRole:'jefe_compras',node:'',reason:'',supplierId:'',quantities:{}};
export default function PurchaseSuggestionForm({onCancel,onCreate}){
 const [step,setStep]=useState(0),[draft,setDraft]=useState(initial),[error,setError]=useState(''),[busy,setBusy]=useState(false);
 const directory=useSuggestionNodes(),selectedNode=directory.items.find(n=>n.id===draft.node);
 const catalog=useSuggestionCatalog(directory,draft.supplierId,step>0),supplier=catalog.suppliers.items.find(s=>s.id===draft.supplierId);
 const lines=catalog.products.items.filter(p=>Object.hasOwn(draft.quantities,p.id)).map(p=>({...p,quantity:draft.quantities[p.id]}));
 const heading=useRef(null),submitted=useRef(false),previousScope=useRef(''),draftId=useRef(crypto.randomUUID());
 useEffect(()=>{if(directory.scope&&previousScope.current&&directory.scope!==previousScope.current){setDraft(initial);draftId.current=crypto.randomUUID();submitted.current=false;setStep(0);setError('El contexto cambió. Selecciona el nodo de la empresa actual.');}if(directory.scope)previousScope.current=directory.scope;},[directory.scope]);
 useEffect(()=>{heading.current?.focus({preventScroll:true});},[step]);
 const change=(field,value)=>{setDraft(old=>({...old,[field]:value}));setError('');};
 const validate=index=>{
  if(index===0&&(!/^\d{4}-\d{2}-\d{2}$/.test(draft.date)||Number.isNaN(Date.parse(draft.date))))return 'Indica una fecha valida.';
  if(index===0&&!['jefe_compras','operador_nodo'].includes(draft.originRole))return 'Selecciona el origen de la sugerencia.';
  if(index===0&&!selectedNode)return 'Selecciona un nodo autorizado de la empresa activa.';
  if(index===0&&!draft.reason.trim())return 'Describe la necesidad de compra.';
  if(index===1&&!supplier)return 'Selecciona un proveedor autorizado.';
  if(index===1&&!lines.length)return 'Selecciona al menos un producto del proveedor.';
  if(index===1&&lines.length!==Object.keys(draft.quantities).length)return 'Los productos disponibles cambiaron. Revisa la seleccion.';
  if(index===1&&lines.some(l=>!/^\d+(\.\d{1,6})?$/.test(l.quantity)||Number(l.quantity)<=0||Number(l.quantity)>1000000))return 'Indica una cantidad mayor que cero para cada producto, hasta 1.000.000 y con hasta seis decimales.';
  return '';
 };
 const advance=async e=>{
  e.preventDefault();
  const issue=step===2?validate(0)||validate(1):validate(step);
  if(issue){setError(issue);return;}
  if(step<2){setStep(step+1);return;}
  if(submitted.current||busy)return;
  const id=draftId.current,first=lines[0];
  const row={date:draft.date,originRole:draft.originRole,generationSource:'manual',status:'pendiente',id,reference:'BORRADOR-'+id.slice(0,8).toUpperCase(),origin:'finanzas',
   node:selectedNode.id,nodeName:selectedNode.name,tenantId:directory.tenant,companyId:directory.company,
   supplier:supplier.name,supplierId:supplier.id,product:lines.length===1?first.name:lines.length+' productos',
   productCode:lines.length===1?first.code:'',quantity:lines.length===1?Number(first.quantity):null,
   price:lines.length===1&&first.cost!==null?Number(first.cost):null,reason:draft.reason.trim(),
   lines:lines.map(l=>({...l,systemQuantity:null,operatorQuantity:draft.originRole==='operador_nodo'?l.quantity:null,total:lineCost(l.quantity,l.cost)})),totals:suggestionTotals(lines),
   stock:null,createdAt:new Date().toISOString(),localOnly:true};
  submitted.current=true;setBusy(true);try{await onCreate(row);}catch(error){submitted.current=false;setError(error.message||'No se pudo crear la compra. Tus datos se conservan; vuelve a intentarlo.');}finally{setBusy(false);}
 };
 return <section className="purchase-summary purchase-suggestion-create" aria-labelledby="create-suggestion-title">
  <p className="purchase-summary-breadcrumb">Finanzas <span>/</span> Administración <span>/</span> Gestión de compras</p>
  <header className="purchase-summary-heading"><div><h1 id="create-suggestion-title">Crear sugerencia de compra</h1><p>Inicia una necesidad desde Finanzas. No necesitas una propuesta de Inventario.</p></div><button type="button" className="secondary" disabled={busy} onClick={onCancel}>Volver a sugerencias</button></header>
  <form className="supplier-create-wizard" onSubmit={advance} noValidate>
   <header className="supplier-wizard-header"><ol aria-label="Pasos para crear sugerencia">{steps.map((label,index)=><li key={label} className={index===step?'current':index<step?'complete':''} aria-current={index===step?'step':undefined}><span className="supplier-wizard-number" aria-hidden="true">{index<step?'✓':index+1}</span><span>{label}</span></li>)}</ol><p className="supplier-wizard-progress" role="status">Paso {step+1} de 3</p><h2 ref={heading} tabIndex={-1}>{steps[step]}</h2></header>
   {step===0&&<div className="suggestion-create-fields">
    <label>Fecha de la sugerencia<input type="date" required value={draft.date} onChange={e=>change('date',e.target.value)}/></label>
    <div><span>Origen de la sugerencia</span><p>Jefe de compras · Finanzas</p></div>
    <label>Nodo de destino<select required aria-describedby="suggestion-node-help" disabled={busy||directory.loading||Boolean(directory.error)||!directory.items.length} value={selectedNode?draft.node:''} onChange={e=>change('node',e.target.value)}><option value="">{directory.loading?'Cargando nodos…':directory.error?'Nodos no disponibles':directory.items.length?'Seleccionar nodo…':'No hay nodos registrados'}</option>{directory.items.map(node=><option key={node.id} value={node.id}>{node.name}{node.code?' · '+node.code:''}</option>)}</select><small id="suggestion-node-help">{directory.companyName?'Nodos registrados de '+directory.companyName+'.':'Se consulta el directorio autorizado de la empresa activa.'}</small></label>
    {directory.error&&<div role="alert"><p>{directory.error}</p><button type="button" className="secondary" onClick={directory.retry}>Reintentar nodos</button> <a href="/?datos=reales">Abrir sesión y contexto de Finanzas</a></div>}
    {!directory.loading&&!directory.error&&!directory.items.length&&<p role="status">No hay nodos registrados disponibles para esta empresa.</p>}
    {directory.limited&&<p role="status">Se muestran hasta 100 nodos, límite actual del directorio.</p>}
    <label className="suggestion-create-full">Necesidad de compra<textarea rows={4} maxLength={2000} required value={draft.reason} onChange={e=>change('reason',e.target.value)}/></label>
    <div><span>Origen</span><p>Finanzas · Creación manual</p></div>
   </div>}
   {step===1&&<SuggestionProductsStep catalog={catalog} supplierId={draft.supplierId} onSupplier={supplierId=>{setDraft(old=>({...old,supplierId,quantities:{}}));setError('');}} quantities={draft.quantities} onToggle={(id,checked)=>{setDraft(old=>{const quantities={...old.quantities};if(checked)quantities[id]='';else delete quantities[id];return {...old,quantities};});setError('');}} onQuantity={(id,value)=>{setDraft(old=>({...old,quantities:{...old.quantities,[id]:value}}));setError('');}}/>}
   {step===2&&<div className="supplier-wizard-review"><dl>{[['Fecha',draft.date],['Origen',draft.originRole==='operador_nodo'?'Operador de nodo':'Jefe de compras'],['Nodo',selectedNode?.name||'Selecciona un nodo'],['Necesidad',draft.reason],['Proveedor',supplier?.name||'Selecciona un proveedor'],['Estado al guardar','Aprobada automáticamente']].map(([label,value])=><React.Fragment key={label}><dt>{label}</dt><dd>{value}</dd></React.Fragment>)}</dl>
    <div className="table-scroll"><table><thead><tr>{['Producto','Cantidad','Costo unitario','Subtotal'].map(t=><th key={t} scope="col">{t}</th>)}</tr></thead><tbody>{lines.map(l=><tr key={l.id}><td>{l.name}</td><td>{l.quantity}</td><td>{displayCost(l.cost,l.currency)}</td><td>{displayCost(lineCost(l.quantity,l.cost),l.currency)}</td></tr>)}</tbody></table></div><SuggestionTotals lines={lines}/>
   </div>}
   <p className="purchase-summary-footnote">Al guardar, la compra creada desde Finanzas queda aprobada y genera su orden en la misma operación. Si falla, el formulario conserva tus datos.</p>
   {error&&<p className="notice error" role="alert">{error}</p>}
   <div className="suggestion-create-actions"><button type="button" className="secondary" disabled={busy} onClick={step?()=>{setStep(step-1);setError('');}:onCancel}>{step?'Anterior':'Cancelar'}</button><button type="submit" disabled={busy||directory.loading||Boolean(directory.error)||!directory.items.length||step>0&&(catalog.suppliers.loading||catalog.products.loading||Boolean(catalog.suppliers.error||catalog.products.error))}>{busy?'Guardando…':step===2?'Crear compra aprobada':'Continuar'}</button></div>
  </form>
 </section>;
}
