import React,{useEffect,useRef,useState} from 'react';
import {stageInvoiceDraft} from './invoiceDraftTransfer.mjs';
const API=window.location.origin==='https://finanzas-dev.uonify.com'?window.location.origin:'https://qx8nmypdhi.execute-api.us-west-1.amazonaws.com';
const fields=[['supplier','Proveedor'],['supplier_tax_id','Identificación fiscal'],['supplier_address','Dirección del proveedor'],['invoice_number','Número de factura'],['invoice_date','Fecha de factura'],['due_date','Vencimiento'],['currency','Moneda'],['subtotal','Subtotal'],['tax','Impuestos'],['discount','Descuento'],['total','Total'],['amount_due','Importe pendiente']];
const lineFields=[['description','Descripción'],['quantity','Cantidad'],['unit_price','Precio unitario'],['total','Total']];
const failures={unsupported_document:'Usa una imagen o un PDF de una sola página, sin contraseña.',document_too_large:'El documento excede el límite del servicio.',unreadable_document:'No se pudo leer el documento. Prueba una imagen más nítida.',service_busy:'El servicio está ocupado. Puedes iniciar otro reconocimiento más tarde.',source_unavailable:'El archivo original no está disponible.',service_access_denied:'El servicio de reconocimiento no tiene acceso. Comunícalo al administrador.'};
const invoiceDate=value=>{
 const text=String(value||'').trim();
 let iso=text;
 if(!/^\d{4}-\d{2}-\d{2}$/.test(iso)){
  const match=text.match(/^(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4})$/);
  if(!match)return '';
  const [,day,month,year]=match;
  iso=`${year}-${month.padStart(2,'0')}-${day.padStart(2,'0')}`;
 }
 const [year,month,day]=iso.split('-').map(Number),date=new Date(Date.UTC(year,month-1,day));
 return date.getUTCFullYear()===year&&date.getUTCMonth()===month-1&&date.getUTCDate()===day?iso:'';
};
const invoiceDecimal=value=>{
 const text=String(value||'').trim().replace(/\s/g,'');
 if(!text)return '';
 if(/^\d{1,3}(?:\.\d{3})+,\d+$/.test(text))return text.replace(/\./g,'').replace(',','.');
 if(/^\d+,\d+$/.test(text))return text.replace(',','.');
 if(/^\d{1,3}(?:,\d{3})+(?:\.\d+)?$/.test(text))return text.replace(/,/g,'');
 return text;
};
export default function InvoiceRecognition({workspace,orderId,row,order,navigate}){
 const {request,tenant,company,context,denied}=workspace;
 const [busy,setBusy]=useState(false),[job,setJob]=useState(null),[result,setResult]=useState(null),[error,setError]=useState('');
 const active=useRef(true),controller=useRef(new AbortController());
 useEffect(()=>{active.current=true;controller.current=new AbortController();return()=>{active.current=false;controller.current.abort();};},[]);
 const endpoint=API+'/v1/administration/compras/ordenes/'+orderId+'/archivos-factura/reconocimiento';
 const headers={'X-MasterERP-Tenant-Id':tenant};
 const poll=async session=>{
  for(let i=0;i<40;i++){
   if(!active.current)return;
   const r=await fetch(session.result_url,{credentials:'omit',cache:'no-store',signal:controller.current.signal});
   if(r.ok){const data=await r.json();if(data.job_id!==session.job_id||!['succeeded','failed'].includes(data.status))throw new Error('invalid_result');
    if(!active.current)return;if(data.status==='failed')throw new Error(failures[data.error]||'No se pudo reconocer el documento. Puedes reintentarlo.');
    if(!Array.isArray(data.documents))throw new Error('invalid_result');setResult(data);setError('');return;}
   if(![403,404].includes(r.status))throw new Error('El servicio no pudo consultar el resultado.');
   await new Promise(resolve=>setTimeout(resolve,2000));
  }
  if(active.current)setError('El reconocimiento sigue pendiente. Pulsa «Consultar resultado» para revisarlo sin iniciar otro análisis.');
 };
 const recognize=async existing=>{
  if(busy)return;setBusy(true);setError('');
  try{
   let session;
   if(existing){const r=await request(endpoint+'?'+new URLSearchParams({company_id:company,job_id:existing.job_id}),{headers,signal:controller.current.signal});session=r.data;}
   else{
    const r=await request(endpoint,{method:'POST',headers:{...headers,'Content-Type':'application/json'},body:JSON.stringify({company_id:company,object:row.object}),signal:controller.current.signal});
    if(!active.current)return;session=r.data;setJob(session);setResult(null);
    const uploaded=await fetch(session.request_url,{method:'PUT',headers:session.request_headers,body:session.request_body,credentials:'omit',signal:controller.current.signal});
    if(!uploaded.ok&&uploaded.status!==412)throw new Error('No se pudo iniciar el reconocimiento. Reintenta.');
   }
   if(active.current)await poll(session);
  }catch(e){if(!active.current||e.name==='AbortError')return;if(e.status===403)denied();setError(e.status===401?'Tu sesión ha caducado.':e.status===403?'No tienes permiso para reconocer esta factura.':e.status===503?'El reconocimiento todavía no está disponible.':e.message==='invalid_result'?'El resultado no tiene el formato esperado.':e.message||'No se pudo reconocer la factura.');}
  finally{if(active.current)setBusy(false);}
 };
 const change=(doc,key,value,line=null)=>setResult(old=>({...old,documents:old.documents.map((item,index)=>index!==doc?item:line===null?{...item,fields:{...item.fields,[key]:{...item.fields[key],value}}}:{...item,lines:item.lines.map((entry,n)=>n!==line?entry:{...entry,[key]:{...entry[key],value}})})}));
 const prepareDraft=doc=>{
  const scope=JSON.stringify([tenant,company]);
  const source={id:order.id,numero:order.numero||'',proveedor:order.proveedor||'',moneda:order.moneda||'',total:order.total||''};
  const lines=(doc.lines||[]).map(line=>({
   descripcion:String(line.description?.value||'').trim(),
   cantidad:invoiceDecimal(line.quantity?.value),
   precio_unitario:invoiceDecimal(line.unit_price?.value),
  }));
  stageInvoiceDraft({scope,orderId:order.id,source,documento:{
   proveedor_id:order.proveedor_id||'',origen_id:order.id,
   fecha:invoiceDate(doc.fields?.invoice_date?.value),
   numero:String(doc.fields?.invoice_number?.value||'').trim(),serie:'',
   moneda:order.moneda||'',tipo_cambio:order.tipo_cambio||'1',
   cambio_fecha:order.cambio_fecha||order.fecha||'',
   cambio_fuente:order.cambio_fuente||'misma moneda',
   lineas:lines.length?lines:[{descripcion:'',cantidad:'',precio_unitario:''}],
  }});
  navigate('/modulos/finanzas/administracion/facturas-proveedores/nuevo');
 };
 if(!context.permissions.includes('administration.purchases.write'))return null;
 return <div><button type="button" className="secondary" disabled={busy} onClick={()=>recognize(null)}>{busy?'Reconociendo…':'Reconocer factura'}</button>{job&&!busy&&!result&&<button type="button" className="secondary" onClick={()=>recognize(job)}>Consultar resultado</button>}
  {busy&&<p role="status">Analizando el archivo con Amazon Textract. No cierres esta pantalla.</p>}
  {error&&<p className="notice error" role="alert">{error}</p>}
  {result&&<section aria-label="Revisión de datos reconocidos"><h3>Datos propuestos por IA</h3><p>Revisa y corrige cada dato. Los cambios de esta revisión solo permanecen en esta pantalla; no se guarda ni contabiliza una factura.</p>
   {!result.documents.length&&<p>No se detectaron datos de una factura. Prueba un documento más legible.</p>}
   {result.documents.map((doc,index)=><fieldset key={index}><legend>Documento {index+1}</legend><div style={{display:'grid',gridTemplateColumns:'repeat(auto-fit,minmax(min(100%,220px),1fr))',gap:16}}>{fields.map(([key,label])=><label key={key}>{label}<input value={doc.fields?.[key]?.value||''} maxLength={2000} onChange={e=>change(index,key,e.target.value)}/><small>{doc.fields?.[key]?.ambiguous?'Valores diferentes detectados: '+doc.fields[key].alternatives.map(v=>v.value).join(' / ')+'. Revisa el original.':doc.fields?.[key]?.confidence==null?'No detectado':Math.round(doc.fields[key].confidence)+'% de confianza de detección · Revisar'}</small></label>)}</div>
    {doc.truncated&&<p className="notice">Se muestran las primeras 200 líneas. Revisa el documento completo.</p>}<h4>Productos y servicios detectados</h4>{doc.lines?.length?<div className="table-scroll"><table><thead><tr>{lineFields.map(([key,label])=><th key={key}>{label}</th>)}</tr></thead><tbody>{doc.lines.map((line,n)=><tr key={n}>{lineFields.map(([key,label])=><td key={key}><input aria-label={label+' de línea '+(n+1)+' del documento '+(index+1)} value={line[key]?.value||''} maxLength={2000} onChange={e=>change(index,key,e.target.value,n)}/></td>)}</tr>)}</tbody></table></div>:<p>No se detectaron líneas de productos. No se inventaron cantidades ni precios.</p>}
   </fieldset>)}
   <p>Primera versión: imágenes y PDF de una página, hasta 10 MB. La confianza indica detección, no validez fiscal.</p><p>La orden define el proveedor y la moneda. Continúa para corregir la fecha, completar datos faltantes y guardar un borrador de factura. El botón de guardado aparece en el siguiente formulario; no registra ni contabiliza automáticamente.</p><div className="actions"><button type="button" disabled={!order||!navigate||!result.documents.length} onClick={()=>prepareDraft(result.documents[0])}>Continuar a guardar factura</button><button type="button" className="secondary" onClick={()=>{setResult(null);setJob(null);setError('');}}>Descartar revisión</button></div>
  </section>}
 </div>;
}
