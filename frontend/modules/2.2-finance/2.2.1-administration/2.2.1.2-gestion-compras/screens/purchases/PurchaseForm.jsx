import SupplierWizardHeader from '../../../screens/parties/SupplierWizardHeader.jsx';
import React,{useState} from 'react';
export const purchaseKinds={
 'solicitudes-compra':{title:'Compras',singular:'compra',api:'solicitudes'},
 'ordenes-compra':{title:'Órdenes de compra',singular:'orden',api:'ordenes',source:'solicitudes',sourceLabel:'Solicitud de origen'},
 'facturas-proveedores':{title:'Facturas de proveedores',singular:'factura',api:'facturas',source:'ordenes',sourceLabel:'Orden de origen'},
};
const day=()=>new Date().toLocaleDateString('en-CA');
export function emptyPurchase(base){return {proveedor_id:'',origen_id:'',fecha:day(),numero:'',serie:'',moneda:base,tipo_cambio:'1',cambio_fecha:day(),cambio_fuente:'misma moneda',lineas:[{descripcion:'',cantidad:'1',precio_unitario:'0'}]};}
export function purchasePayload(row){return Object.fromEntries(['proveedor_id','origen_id','fecha','numero','serie','moneda','tipo_cambio','cambio_fecha','cambio_fuente','lineas'].map(k=>[k,k==='lineas'?row.lineas.map(l=>({descripcion:l.descripcion,cantidad:l.cantidad,precio_unitario:l.precio_unitario})):row[k]??'']));}

function decimalParts(value,maxDecimals=6){
 const text=String(value??'').trim();
 if(text.length>100||!/^[0-9]+(?:\.[0-9]+)?$/.test(text))return null;
 const [whole,fraction='']=text.split('.');
 if(fraction.length>maxDecimals)return null;
 return {whole:BigInt(whole),fraction:BigInt(fraction||'0'),scale:fraction.length};
}
function amountScale(quantity,price){
 let numerator=quantity.whole*10n**BigInt(quantity.scale)+quantity.fraction;
 let other=price.whole*10n**BigInt(price.scale)+price.fraction;
 let scale=quantity.scale+price.scale;
 let product=numerator*other;
 while(scale>0&&product%10n===0n){product/=10n;scale--;}
 return scale;
}
function validateDraft(draft,options){
 const errors=[];
 if(!draft.proveedor_id)errors.push('Proveedor: selecciona un proveedor.');
 if(!draft.origen_id&&['ordenes','facturas'].includes(options.kindApi))errors.push('Documento de origen: selecciona el documento correspondiente.');
 if(!/^\d{4}-\d{2}-\d{2}$/.test(draft.fecha||''))errors.push('Fecha: indica una fecha válida.');
 if(!draft.moneda)errors.push('Moneda: selecciona una moneda.');
 const rate=decimalParts(draft.tipo_cambio,12);
 if(!rate||rate.whole>=1000000000000000000n||(rate.whole===0n&&rate.fraction===0n))errors.push('Tipo de cambio: usa un número positivo, con punto decimal y hasta 12 decimales.');
 if(!/^\d{4}-\d{2}-\d{2}$/.test(draft.cambio_fecha||''))errors.push('Fecha del cambio: indica una fecha válida.');
 if(!String(draft.cambio_fuente||'').trim())errors.push('Fuente del cambio: indica la fuente.');
 if(!Array.isArray(draft.lineas)||draft.lineas.length<1||draft.lineas.length>100)errors.push('Líneas: agrega entre 1 y 100 productos.');
 const decimals=options.monedas.find(currency=>currency.codigo===draft.moneda)?.decimales??2;
 (draft.lineas||[]).forEach((item,index)=>{
  const number=index+1;
  if(!String(item.descripcion||'').trim())errors.push(`Línea ${number} · Descripción: este campo es obligatorio.`);
  const quantity=decimalParts(item.cantidad),price=decimalParts(item.precio_unitario);
  if(!quantity||quantity.whole>=1000000000000000000n)errors.push(`Línea ${number} · Cantidad: escribe un número positivo con punto decimal, hasta 6 decimales y sin separadores de miles.`);
  else if(quantity.whole===0n&&quantity.fraction===0n)errors.push(`Línea ${number} · Cantidad: debe ser mayor que cero.`);
  if(!price||price.whole>=1000000000000000000n)errors.push(`Línea ${number} · Precio unitario: usa punto decimal, hasta 6 decimales y sin separadores de miles.`);
  if(quantity&&price&&amountScale(quantity,price)>decimals)errors.push(`Línea ${number} · Total: cantidad × precio excede los ${decimals} decimales permitidos para ${draft.moneda}.`);
 });
 return errors;
}

export default function PurchaseForm({kind,draft,setDraft,options,sources,onSource,moreSuppliers,moreSources,save,busy,cancel,editing}){
 const [loadingSource,setLoadingSource]=useState(false);
 const [validationErrors,setValidationErrors]=useState([]);
 const [step,setStep]=useState(0);
 const wizard=!editing&&kind.api==='ordenes';
 const submit=event=>{
  event.preventDefault();setValidationErrors([]);
  if(wizard&&step<2){
   const fields=step===0?validateDraft(draft,{...options,kindApi:null}):validateDraft({...draft,proveedor_id:'x',origen_id:'x',fecha:draft.fecha,tipo_cambio:'1',cambio_fecha:draft.cambio_fecha,cambio_fuente:draft.cambio_fuente},{...options,kindApi:null});
   const relevant=step===0?fields.filter(message=>!message.startsWith('Línea')):fields.filter(message=>message.startsWith('Línea'));
   if(relevant.length){setValidationErrors(relevant);return;}
   setStep(value=>value+1);return;
  }
  const errors=validateDraft({...draft,kindApi:kind.api},{...options,kindApi:kind.api});
  if(errors.length){setValidationErrors(errors);return;}
  save(event);
 };
 const update=(key,value)=>setDraft(d=>({...d,[key]:value}));
 const line=(index,key,value)=>setDraft(d=>({...d,lineas:d.lineas.map((l,i)=>i===index?{...l,[key]:value}:l)}));
 return <form noValidate className={'supplier-form purchase-form'+(wizard?' supplier-create-wizard':'')} onSubmit={submit}>
  {wizard&&<SupplierWizardHeader step={step} variant="orden"/>}
  {(!wizard||step===0)&&<section className="panel"><h2>Datos del borrador</h2><div className="supplier-fields">
   {kind.source&&<label>{kind.sourceLabel}<select aria-label={kind.sourceLabel} required disabled={editing||busy||loadingSource} value={draft.origen_id} onChange={async e=>{setLoadingSource(true);try{await onSource(e.target.value);}finally{setLoadingSource(false);}}}><option value="">Selecciona el documento</option>{sources.map(s=><option key={s.id} value={s.id}>{s.numero||s.id} · {s.proveedor} · {s.moneda} {s.total}</option>)}</select></label>}
   {kind.source&&moreSources&&<button type="button" className="secondary" disabled={busy} onClick={moreSources}>Cargar más documentos</button>}
   <label>Proveedor<select aria-label="Proveedor" required value={draft.proveedor_id} disabled={Boolean(kind.source)||busy} onChange={e=>update('proveedor_id',e.target.value)}><option value="">Selecciona un proveedor</option>{options.proveedores.map(s=><option key={s.id} value={s.id}>{s.codigo} · {s.nombre}</option>)}</select></label>
   {moreSuppliers&&<button type="button" className="secondary" disabled={busy} onClick={moreSuppliers}>Cargar más proveedores</button>}
   <label>Fecha<input required type="date" value={draft.fecha} onChange={e=>update('fecha',e.target.value)}/></label>
   <label>{kind.api==='facturas'?'Número de factura del proveedor':'Referencia'}<input maxLength={80} value={draft.numero} onChange={e=>update('numero',e.target.value)} placeholder={kind.api==='facturas'?'Número indicado por el proveedor':'Referencia del borrador'}/></label>
   <label>Serie<input maxLength={40} value={draft.serie} onChange={e=>update('serie',e.target.value)}/></label>
   <label>Moneda<select aria-label="Moneda" required value={draft.moneda} disabled={Boolean(kind.source)} onChange={e=>{const same=e.target.value===options.moneda_base;setDraft(d=>({...d,moneda:e.target.value,tipo_cambio:same?'1':'',cambio_fuente:same?'misma moneda':''}));}}>{options.monedas.map(m=><option key={m.codigo}>{m.codigo}</option>)}</select></label>
   <label>Tipo de cambio a {options.moneda_base}<input required inputMode="decimal" pattern="[0-9]+([.][0-9]{1,12})?" value={draft.tipo_cambio} readOnly={draft.moneda===options.moneda_base} onChange={e=>update('tipo_cambio',e.target.value)}/></label>
   <label>Fecha del cambio<input type="date" required value={draft.cambio_fecha} onChange={e=>update('cambio_fecha',e.target.value)}/></label>
   <label>Fuente del cambio<input required maxLength={120} value={draft.cambio_fuente} onChange={e=>update('cambio_fuente',e.target.value)}/></label>
  </div></section>}
  {(!wizard||step===1)&&<section className="panel"><h2>Detalles</h2><p className="muted">Importes en {draft.moneda}. Usa punto decimal. El servidor calcula el total y valida la precisión de la moneda; no se calculan impuestos.</p>
   {draft.lineas.map((l,i)=><fieldset key={i}><legend>Línea {i+1}</legend><div className="supplier-fields">
    <label>Descripción<input required maxLength={500} value={l.descripcion} onChange={e=>line(i,'descripcion',e.target.value)}/></label>
    <label>Cantidad<input required inputMode="decimal" pattern="[0-9]+([.][0-9]{1,6})?" value={l.cantidad} onChange={e=>line(i,'cantidad',e.target.value)}/></label>
    <label>Precio unitario<input required inputMode="decimal" pattern="[0-9]+([.][0-9]{1,6})?" value={l.precio_unitario} onChange={e=>line(i,'precio_unitario',e.target.value)}/></label>
    <button type="button" className="secondary" disabled={draft.lineas.length===1||busy} onClick={()=>setDraft(d=>({...d,lineas:d.lineas.filter((_,j)=>j!==i)}))}>Quitar línea {i+1}</button>
   </div></fieldset>)}
   <button type="button" className="secondary" disabled={draft.lineas.length>=100||busy} onClick={()=>setDraft(d=>({...d,lineas:[...d.lineas,{descripcion:'',cantidad:'1',precio_unitario:'0'}]}))}>Añadir línea</button>
  </section>}
  {wizard&&step===2&&<section className="supplier-wizard-review panel" aria-label="Resumen de la orden"><h3>Resumen de la orden</h3><dl><dt>Solicitud de origen</dt><dd>{sources.find(source=>source.id===draft.origen_id)?.numero||draft.origen_id}</dd><dt>Proveedor</dt><dd>{options.proveedores.find(supplier=>supplier.id===draft.proveedor_id)?.nombre||'Sin proveedor'}</dd><dt>Referencia</dt><dd>{draft.numero||'Sin referencia'}</dd><dt>Fecha</dt><dd>{draft.fecha}</dd><dt>Moneda</dt><dd>{draft.moneda}</dd><dt>Líneas</dt><dd>{draft.lineas.length}</dd></dl><div className="table-scroll"><table><thead><tr><th>Descripción</th><th>Cantidad</th><th>Precio unitario</th></tr></thead><tbody>{draft.lineas.map((row,index)=><tr key={index}><td>{row.descripcion}</td><td>{row.cantidad}</td><td>{row.precio_unitario}</td></tr>)}</tbody></table></div><p>Los totales definitivos los calcula el servidor al guardar. Puedes volver atrás sin perder los datos.</p></section>}
  {validationErrors.length>0&&<div className="notice error" role="alert"><strong>Corrige estos datos antes de guardar:</strong><ul>{validationErrors.map((message,index)=><li key={index}>{message}</li>)}</ul></div>}
  <p className="notice">Se guarda un borrador. No aprueba, emite, mueve inventario ni crea cuentas por pagar.</p>
  <div className={wizard?'actions supplier-wizard-actions':'actions'}>{wizard&&step>0&&<button type="button" className="secondary" disabled={busy||loadingSource} onClick={()=>setStep(value=>value-1)}>Anterior</button>}<button disabled={busy||loadingSource}>{busy?'Guardando…':wizard&&step<2?'Continuar':'Guardar borrador'}</button><button type="button" className="secondary" disabled={busy} onClick={cancel}>Cancelar</button></div>
 </form>;
}
