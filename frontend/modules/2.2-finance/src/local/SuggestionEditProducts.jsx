import React,{useState} from 'react';
import useSuggestionNodes from './useSuggestionNodes.jsx';
import useSuggestionCatalog from './useSuggestionCatalog.jsx';
import SuggestionProductsStep from './SuggestionProductsStep.jsx';

export default function SuggestionEditProducts({suggestion,onSave,onCancel}){
 const directory=useSuggestionNodes(),catalog=useSuggestionCatalog(directory,suggestion.supplierId,true);
 const [quantities,setQuantities]=useState(()=>Object.fromEntries(suggestion.lines.map(l=>[l.id,String(l.quantity)])));
 const [busy,setBusy]=useState(false),[error,setError]=useState('');
 const original=new Map(suggestion.lines.map(l=>[l.id,l]));
 const products=[...suggestion.lines,...catalog.products.items.filter(p=>!original.has(p.id))];
 const view={...catalog,products:{...catalog.products,items:products}};
 const scopeMatches=directory.tenant===suggestion.tenantId&&directory.company===suggestion.companyId;
 const save=async()=>{
  const lines=products.filter(p=>Object.hasOwn(quantities,p.id)).map(p=>({...p,quantity:quantities[p.id]}));
  if(!scopeMatches){setError('El contexto cambió. Vuelve a la empresa de esta compra.');return;}
  if(!lines.length||lines.length>100||lines.some(l=>!/^\d+(\.\d{1,6})?$/.test(l.quantity)||Number(l.quantity)<=0||Number(l.quantity)>1000000)){
   setError('Revisa las cantidades. Se admiten hasta 100 productos con cantidades mayores que cero.');return;
  }
  setBusy(true);setError('');try{await onSave({...suggestion,lines});}catch(e){setError(e.message||'No se pudo guardar. Tus cambios se conservan.');}finally{setBusy(false);}
 };
 return <section className="panel" aria-labelledby="edit-suggestion-products-title"><h2 id="edit-suggestion-products-title">Editar productos</h2>
  <p>Añade productos del mismo proveedor o cambia cantidades. Los productos originales y sus propuestas se conservan. Si ya hay una orden editable, se actualizará al guardar.</p>
  <SuggestionProductsStep catalog={view} supplierId={suggestion.supplierId} supplierLocked lockedProducts={[...original.keys()]} quantities={quantities}
   onSupplier={()=>{}} onToggle={(id,checked)=>{if(original.has(id))return;setQuantities(old=>{const next={...old};if(checked)next[id]='';else delete next[id];return next;});}}
   onQuantity={(id,value)=>setQuantities(old=>({...old,[id]:value}))}/>
  {directory.error&&<p role="alert">{directory.error}</p>}{error&&<p className="notice error" role="alert">{error}</p>}
  <div className="actions"><button type="button" disabled={busy||!scopeMatches||directory.loading||catalog.products.loading||Boolean(directory.error||catalog.products.error||catalog.suppliers.error)} onClick={save}>{busy?'Guardando…':'Guardar productos y cantidades'}</button><button type="button" className="secondary" disabled={busy} onClick={onCancel}>Cancelar edición</button></div>
 </section>;
}
