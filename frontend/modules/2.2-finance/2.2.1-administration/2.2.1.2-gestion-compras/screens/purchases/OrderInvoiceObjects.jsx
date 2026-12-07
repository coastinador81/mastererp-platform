import React,{useEffect,useRef,useState} from 'react';
import InvoiceRecognition from './InvoiceRecognition.jsx';
const API=window.location.origin==='https://finanzas-dev.uonify.com'?window.location.origin:'https://qx8nmypdhi.execute-api.us-west-1.amazonaws.com';
const messages={401:'Tu sesión ha caducado.',403:'No tienes permiso para gestionar los archivos de esta orden.',404:'La orden o sus archivos no están disponibles.',503:'El servicio de archivos no está disponible. Puedes reintentar.'};
export default function OrderInvoiceObjects({workspace,orderId,order,navigate}){
 const {tenant,company,context,request,denied}=workspace;
 const canWrite=context.permissions.includes('administration.purchases.write');
 const [rows,setRows]=useState([]),[file,setFile]=useState(null),[busy,setBusy]=useState(false),[retiring,setRetiring]=useState(''),[loading,setLoading]=useState(true),[error,setError]=useState(''),[reload,setReload]=useState(0),[next,setNext]=useState(''),[cursor,setCursor]=useState('');
 const alive=useRef(false),controller=useRef(null),input=useRef(null),pending=useRef(null);
 const base=API+'/v1/administration/compras/ordenes/'+orderId+'/archivos-factura';
 const headers={'X-MasterERP-Tenant-Id':tenant};
 const fail=e=>{if(!alive.current||e.name==='AbortError')return;setError(messages[e.status]||'No se pudo completar la operación. Puedes reintentar sin perder el archivo seleccionado.');if(e.status===403)denied();};
 useEffect(()=>{alive.current=true;controller.current=new AbortController();return()=>{alive.current=false;controller.current.abort();};},[tenant,company,orderId]);
 useEffect(()=>{let live=true;setLoading(true);setError('');
  (async()=>{try{
   const r=await request(base+'?'+new URLSearchParams({company_id:company,...(cursor?{continuation:cursor}:{})}),{headers,signal:controller.current.signal});
   if(!live)return;const result=await fetch(r.data.listing_url,{credentials:'omit',signal:controller.current.signal});
   if(!result.ok)throw new Error('listing_unavailable');
   const xml=new DOMParser().parseFromString(await result.text(),'application/xml');
   if(xml.querySelector('parsererror,Error'))throw new Error('invalid_listing');
   const items=[...xml.getElementsByTagName('Contents')].map(node=>({key:node.getElementsByTagName('Key')[0]?.textContent,size:node.getElementsByTagName('Size')[0]?.textContent,date:node.getElementsByTagName('LastModified')[0]?.textContent})).filter(item=>item.key?.startsWith(r.data.prefix)).map(item=>({...item,object:item.key.slice(r.data.prefix.length)})).filter(item=>!item.object.includes('/'));
   if(live){setRows(items);setNext(xml.getElementsByTagName('NextContinuationToken')[0]?.textContent||'');}
  }catch(e){if(live){setRows([]);fail(e);}}finally{if(live)setLoading(false);}})();return()=>{live=false;};
 },[tenant,company,orderId,cursor,reload]);
 const upload=async e=>{e.preventDefault();if(!file||busy||!canWrite)return;setError('');
  if(file.size<1||file.size>10485760||!['application/pdf','image/png','image/jpeg'].includes(file.type)){setError('Selecciona un PDF, PNG o JPG de hasta 10 MB.');return;}
  setBusy(true);
  try{
   if(!pending.current){const sha256=[...new Uint8Array(await crypto.subtle.digest('SHA-256',await file.arrayBuffer()))].map(v=>v.toString(16).padStart(2,'0')).join('');if(!alive.current)return;
    const r=await request(base+'/subida',{method:'POST',headers:{...headers,'Content-Type':'application/json'},body:JSON.stringify({company_id:company,filename:file.name,content_type:file.type,size:file.size,sha256}),signal:controller.current.signal});
    if(!alive.current)return;pending.current=r.data;}
   const r=await fetch(pending.current.upload_url,{method:'PUT',headers:pending.current.headers,body:file,credentials:'omit',signal:controller.current.signal});
   if(!r.ok&&r.status!==412){if(r.status===403)pending.current=null;throw new Error('upload_failed');}
   if(alive.current){pending.current=null;setFile(null);if(input.current)input.current.value='';setCursor('');setReload(n=>n+1);}
  }catch(e){fail(e);}finally{if(alive.current)setBusy(false);}
 };
 const download=async row=>{try{const r=await request(base+'/descarga?'+new URLSearchParams({company_id:company,object:row.object}),{headers,signal:controller.current.signal});if(!alive.current)return;const a=document.createElement('a');a.href=r.data.download_url;a.rel='noreferrer';document.body.append(a);a.click();a.remove();}catch(e){fail(e);}};
 const retire=async row=>{
  if(!canWrite||retiring||!window.confirm(`¿Eliminar ${row.object.slice(37)} de esta orden?`))return;
  setError('');setRetiring(row.object);
  try{
   const signed=await request(base+'/retirada',{method:'POST',headers:{...headers,'Content-Type':'application/json'},body:JSON.stringify({company_id:company,object:row.object}),signal:controller.current.signal});
   const removed=await fetch(signed.data.delete_url,{method:signed.data.method||'DELETE',credentials:'omit',cache:'no-store',signal:controller.current.signal});
   if(!removed.ok){const error=new Error('invoice_object_delete_rejected');error.status=removed.status;throw error;}
   if(alive.current){setCursor('');setReload(value=>value+1);}
  }catch(e){
   if(!alive.current||e.name==='AbortError')return;
   if(e.message==='invoice_object_delete_rejected')setError(`S3 rechazó la retirada del archivo (HTTP ${e.status}). Revisa permisos y CORS del bucket.`);
   else if(e instanceof TypeError)setError('No se pudo conectar con S3 para retirar el archivo. Revisa la conexión y vuelve a intentarlo.');
   else fail(e);
  }finally{if(alive.current)setRetiring('');}
 };
 return <section className="panel" aria-labelledby="order-invoice-objects"><h2 id="order-invoice-objects">Archivos de factura</h2><p>Guarda el documento recibido del proveedor. La carga no registra ni contabiliza una factura.</p>
  {error&&<p className="notice error" role="alert">{error} <button type="button" className="secondary" onClick={()=>setReload(n=>n+1)}>Reintentar consulta</button></p>}
  {loading?<p role="status">Consultando archivos…</p>:rows.length?<ul>{rows.map(row=><li key={row.object} style={{overflowWrap:'anywhere'}}><button type="button" className="secondary" onClick={()=>download(row)}>{row.object.slice(37)}</button> <span>{Math.ceil(Number(row.size)/1024)} KB</span>{canWrite&&<button type="button" className="secondary" disabled={Boolean(retiring)} onClick={()=>retire(row)}>{retiring===row.object?'Eliminando…':'Eliminar archivo'}</button>}<InvoiceRecognition key={tenant+company+orderId+row.object} workspace={workspace} orderId={orderId} row={row} order={order} navigate={navigate}/></li>)}</ul>:!error&&<p>No hay archivos para esta orden.</p>}
  {(cursor||next)&&<div className="pagination"><button className="secondary" disabled={!cursor||loading} onClick={()=>setCursor('')}>Primera página</button><button className="secondary" disabled={!next||loading} onClick={()=>setCursor(next)}>Siguiente</button></div>}
  {canWrite&&<form onSubmit={upload}><label>Subir factura<input ref={input} style={{maxWidth:'100%'}} type="file" accept="application/pdf,image/png,image/jpeg" disabled={busy} onChange={e=>{pending.current=null;setError('');setFile(e.target.files?.[0]||null);}}/></label><p>PDF, PNG o JPG. Hasta 10 MB.</p><div className="actions">{file&&<button type="button" className="secondary" disabled={busy} onClick={()=>{setFile(null);pending.current=null;setError('');if(input.current)input.current.value='';}}>Quitar archivo</button>}<button type="submit" disabled={busy||!file}>{busy?'Subiendo…':'Subir archivo'}</button></div></form>}
 </section>;
}
