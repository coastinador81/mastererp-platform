import React,{useEffect,useRef,useState} from 'react';
import PurchaseForm,{purchaseKinds,emptyPurchase,purchasePayload} from './PurchaseForm.jsx';
import PurchaseRequestForm from './PurchaseRequestForm.jsx';
import {orderState,orderStateClass} from './purchaseOrders.mjs';
import {takeInvoiceDraft} from './invoiceDraftTransfer.mjs';
const localDevelopment=import.meta.env.DEV&&['127.0.0.1','localhost','[::1]'].includes(window.location.hostname);
const API=window.location.origin==='https://finanzas-dev.uonify.com'||localDevelopment?window.location.origin:'https://qx8nmypdhi.execute-api.us-west-1.amazonaws.com';
const messages={invalid_purchase_line:'Una línea tiene descripción, cantidad o precio vacío o inválido. Revisa las líneas indicadas.',line_amount_precision:'El total calculado de una línea excede los decimales permitidos por la moneda.',invalid_currency_or_reference:'Revisa moneda, tipo de cambio, fechas del cambio y referencia.',supplier_unavailable:'El proveedor no está activo o no pertenece a esta empresa.',incompatible_source:'El documento de origen no corresponde al proveedor o a la moneda seleccionada.',invalid_request:'El servidor rechazó los datos. Revisa los campos obligatorios y el formato de los importes.',401:'Tu sesión ha caducado.',403:'No tienes acceso a esta operación.',404:'El documento no está disponible en esta empresa.',409:'Conflicto: versión obsoleta, origen utilizado o referencia repetida. Recarga el documento.',503:'El servicio no está disponible. Puedes reintentar.'};
export default function Purchases({workspace,capacity,path,navigate}){
 const {tenant,company,context,request,denied}=workspace,kind=purchaseKinds[capacity],base='/modulos/finanzas/administracion/'+capacity;
 const purchaseRequest=kind.api==='solicitudes';
 const tail=path.slice(base.length).split('/').filter(Boolean),create=tail[0]==='nuevo',id=tail[0]&&!create?tail[0]:null,edit=tail[1]==='editar';
 const canRead=context.permissions.includes('administration.purchases.read'),canWrite=context.permissions.includes('administration.purchases.write');
 const [data,setData]=useState(null),[options,setOptions]=useState(null),[sources,setSources]=useState([]),[sourceCursor,setSourceCursor]=useState(null),[supplierMore,setSupplierMore]=useState(false),[originOrders,setOriginOrders]=useState({});
 const [draft,setDraft]=useState(null),[error,setError]=useState(''),[loading,setLoading]=useState(true),[busy,setBusy]=useState(false),[reload,setReload]=useState(0),[cursor,setCursor]=useState(''),[pages,setPages]=useState([]);
 const active=useRef(true),key=useRef(null),supplierCatalog=useRef(null),headers={'X-MasterERP-Tenant-Id':tenant};
 const get=(resource,extra={})=>request(API+'/v1/administration/compras/'+resource+'?'+new URLSearchParams({company_id:company,...extra}),{headers});
 const fail=e=>{if(e.name==='AbortError'||!active.current)return;const reason=messages[e.code]||messages[e.status]||'No se pudo completar la operación. Reintenta el mismo contenido.';setError(reason+(e.correlationId?' Código de seguimiento: '+e.correlationId+'.':''));if(e.status===403)denied();};
 useEffect(()=>{active.current=true;return()=>{active.current=false;};},[]);
 useEffect(()=>{let live=true;setLoading(true);setError('');setData(null);setDraft(null);setOriginOrders({});key.current=null;supplierCatalog.current=null;
  if(!canRead){setLoading(false);return()=>{live=false;};}
  (async()=>{try{
   if(create||edit){const [lookup,result,origins]=await Promise.all([get('opciones',{limit:'100'}),id?get(kind.api+'/'+id):Promise.resolve(null),kind.source?get(kind.source,{limit:'100'}):Promise.resolve(null)]);
    if(!live)return;
    if(purchaseRequest)supplierCatalog.current={firstPage:[...lookup.data.proveedores],complete:null};
    if(result&&!lookup.data.proveedores.some(s=>s.id===result.data.proveedor_id))lookup.data.proveedores.push({id:result.data.proveedor_id,codigo:'',nombre:result.data.proveedor});
    if(result?.data.origen_id&&origins&&!origins.data.items.some(s=>s.id===result.data.origen_id))origins.data.items.push({id:result.data.origen_id,numero:result.data.origen_id,proveedor:result.data.proveedor,moneda:result.data.moneda,total:''});
    const initial=emptyPurchase(lookup.data.moneda_base);
    if(purchaseRequest)initial.lineas[0].precio_unitario='';
    const invoiceDraft=create&&kind.api==='facturas'?takeInvoiceDraft(JSON.stringify([tenant,company])):null;
    const availableSources=origins?.data.items||[];
    if(invoiceDraft?.source&&!availableSources.some(source=>source.id===invoiceDraft.source.id))availableSources.unshift(invoiceDraft.source);
    setOptions(lookup.data);setSupplierMore(lookup.data.proveedores.length===100);setSources(availableSources);setSourceCursor(origins?.data.next_cursor);setData(result?.data||null);setDraft(result?purchasePayload(result.data):invoiceDraft?{...initial,...invoiceDraft.documento}:initial);
   }else{
    const result=await get(kind.api+(id?'/'+id:''),{limit:'10',...(cursor?{after:cursor}:{})});
    if(kind.api==='facturas'&&!id&&Array.isArray(result.data.items)){
     const originIds=[...new Set(result.data.items.map(row=>row.origen_id).filter(Boolean))];
     const linked=await Promise.all(originIds.map(async originId=>[originId,(await get('ordenes/'+originId)).data]));
     if(live){setOriginOrders(Object.fromEntries(linked));setData(result.data);}
    }else if(live)setData(result.data);
   }
  }catch(e){if(live)fail(e);}finally{if(live)setLoading(false);}})();return()=>{live=false;};
 },[path,cursor,reload,tenant,company,canRead,kind.api]);
 const loadPurchaseSuppliers=()=>{
  const catalog=supplierCatalog.current;
  if(!catalog.complete)catalog.complete=(async()=>{
   const suppliers=new Map(),cursors=new Set();
   let page=catalog.firstPage;
   for(;;){
    for(const row of page)suppliers.set(row.id,row);
    if(page.length<100)return [...suppliers.values()];
    const after=page.at(-1).id;
    if(!after||cursors.has(after))throw new Error('supplier_catalog_incomplete');
    cursors.add(after);
    page=(await get('opciones',{limit:'100',after})).data.proveedores;
    if(!active.current||supplierCatalog.current!==catalog)return [];
   }
  })().catch(error=>{catalog.complete=null;if(error.status===403&&active.current&&supplierCatalog.current===catalog)denied();throw error;});
  return catalog.complete;
 };
 const loadSuppliers=async()=>{try{const r=await get('opciones',{limit:'100',after:options.proveedores.at(-1).id});if(active.current){setOptions(o=>({...o,proveedores:[...o.proveedores,...r.data.proveedores]}));setSupplierMore(r.data.proveedores.length===100);}}catch(e){fail(e);}};
 const loadSources=async()=>{try{const r=await get(kind.source,{limit:'100',after:sourceCursor});if(active.current){setSources(s=>[...s,...r.data.items]);setSourceCursor(r.data.next_cursor);}}catch(e){fail(e);}};
 const onSource=async source=>{if(!source){setDraft(emptyPurchase(options.moneda_base));return;}try{const r=await get(kind.source+'/'+source);if(!active.current)return;const parent=r.data;
  setDraft({...purchasePayload(parent),origen_id:parent.id,fecha:new Date().toLocaleDateString('en-CA'),numero:'',serie:''});
  if(!options.proveedores.some(s=>s.id===parent.proveedor_id))setOptions(o=>({...o,proveedores:[...o.proveedores,{id:parent.proveedor_id,codigo:'',nombre:parent.proveedor}]}));
 }catch(e){fail(e);}};
 const save=async e=>{e.preventDefault();if(busy||!canWrite)return;setBusy(true);setError('');const body={company_id:company,documento:draft,...(edit?{version:data.version}:{})},fingerprint=JSON.stringify(body);
  if(!key.current||key.current.fingerprint!==fingerprint)key.current={fingerprint,value:crypto.randomUUID()};
  try{const r=await request(API+'/v1/administration/compras/'+kind.api+(edit?'/'+id:''),{method:edit?'PATCH':'POST',headers:{...headers,'Content-Type':'application/json',...(!edit?{'Idempotency-Key':key.current.value}:{})},body:fingerprint});if(active.current){key.current=null;navigate(base+'/'+r.data.id);}}catch(e){fail(e);}finally{if(active.current)setBusy(false);}
 };
 if(!canRead)return <p className="notice" role="alert">No tienes permiso para consultar compras.</p>;
 if(loading)return <p role="status">Cargando {kind.title.toLowerCase()}…</p>;
 const invoiceOrder=data?.origen_id?originOrders[data.origen_id]:null;
 return <section><div className="page-heading"><div><p className="eyebrow">Finanzas / Administración / Compras</p><h1>{create?(purchaseRequest?'Nueva solicitud de compra':'Crear '+kind.singular):edit?'Editar '+kind.singular:kind.title}</h1></div>{!id&&!create&&canWrite&&<button onClick={()=>navigate(base+'/nuevo')}>Crear {kind.singular}</button>}</div>
  {error&&<div className="notice error" role="alert">{error} <button className="secondary" onClick={()=>setReload(r=>r+1)}>Recargar</button></div>}
  {kind.api==='facturas'&&!id&&!create&&<div className="panel"><h2>Archivos de factura</h2><p>Para subir o consultar el archivo recibido del proveedor, abre su orden de compra y busca «Archivos de factura». Esta carga no crea una factura registrada en el listado inferior.</p><button type="button" className="secondary" onClick={()=>navigate('/modulos/finanzas/administracion/ordenes-compra')}>Ir a órdenes de compra</button></div>}
  {(create||edit)&&!canWrite&&<p className="notice" role="alert">No tienes permiso para guardar compras.</p>}
  {(create||edit)&&draft&&canWrite&&(purchaseRequest
   ?<PurchaseRequestForm {...{draft,setDraft,options,save,busy}} loadSuppliers={loadPurchaseSuppliers} cancel={()=>navigate(id?base+'/'+id:base)}/>
   :<PurchaseForm {...{kind,draft,setDraft,options,sources,onSource,save,busy}} editing={edit} moreSuppliers={supplierMore?loadSuppliers:null} moreSources={sourceCursor?loadSources:null} cancel={()=>navigate(id?base+'/'+id:base)}/>)}
  {id&&!edit&&data&&<div className="panel detail"><p>{kind.api==='facturas'?<>Factura de proveedor · {data.numero||'Sin número de factura'} · Estado de la orden: <strong>{invoiceOrder?orderState(invoiceOrder.estado):'No disponible'}</strong></>:<><strong>{orderState(data.estado)}</strong> · {data.numero||'Sin referencia'}</>} · Versión {data.version}</p><dl><dt>{kind.api==='facturas'?'Número de factura':'Referencia'}</dt><dd>{data.numero||'Sin referencia'}</dd>{kind.api==='facturas'&&<><dt>Orden de compra</dt><dd>{invoiceOrder?.numero||'Sin referencia de orden'}</dd><dt>Nodo</dt><dd>{invoiceOrder?.nodo||'—'}</dd></>}<dt>Proveedor</dt><dd>{data.proveedor}</dd><dt>Fecha</dt><dd>{data.fecha}</dd><dt>Total</dt><dd>{data.moneda} {data.total}</dd><dt>Tipo de cambio</dt><dd>{data.tipo_cambio} · {data.cambio_fecha} · {data.cambio_fuente}</dd></dl>
   <div className="table-scroll"><table><thead><tr><th>Descripción</th><th>Cantidad</th><th>Precio</th><th>Total</th></tr></thead><tbody>{data.lineas.map((l,i)=><tr key={i}><td>{l.descripcion}</td><td>{l.cantidad}</td><td>{l.precio_unitario}</td><td>{l.total}</td></tr>)}</tbody></table></div>
   <div className="actions"><button className="secondary" onClick={()=>navigate(base)}>Volver al listado</button>{canWrite&&data.editable&&<button onClick={()=>navigate(base+'/'+id+'/editar')}>Editar</button>}</div>{!data.editable&&<p className="notice">Tiene un documento derivado; este borrador se conserva sin cambios.</p>}</div>}
  {!id&&!create&&data&&<div className="panel"><div className="table-scroll"><table><thead><tr>{kind.api==='facturas'?<><th>Número de factura</th><th>Orden de compra</th><th>Nodo</th><th>Fecha</th><th>Monto</th><th>Estado de la orden</th></>:<><th>Referencia</th><th>Fecha</th><th>Proveedor</th><th>Total</th><th>Estado</th></>}<th>Acción</th></tr></thead><tbody>{data.items.map(row=>{const sourceOrder=originOrders[row.origen_id];return <tr key={row.id}>{kind.api==='facturas'?<><td>{row.numero||'Sin número'}</td><td>{sourceOrder?<a href={'/?vista=ordenes-compra&datos=reales&id='+encodeURIComponent(sourceOrder.id)} onClick={event=>{event.preventDefault();navigate('/modulos/finanzas/administracion/ordenes-compra/'+sourceOrder.id);}}>{sourceOrder.numero||'Sin referencia'}</a>:'—'}</td><td>{sourceOrder?.nodo||'—'}</td><td>{row.fecha}</td><td>{row.moneda} {row.total}</td><td><span className={orderStateClass(sourceOrder?.estado)}>{sourceOrder?orderState(sourceOrder.estado):'No disponible'}</span></td></>:<><td>{row.numero||'Sin referencia'}</td><td>{row.fecha}</td><td>{row.proveedor}</td><td>{row.moneda} {row.total}</td><td>{orderState(row.estado)}</td></>}<td><button className="secondary" onClick={()=>navigate(base+'/'+row.id)}>Ver detalle</button></td></tr>;})}</tbody></table></div>
   {!data.items.length&&<p className="empty">No hay {kind.title.toLowerCase()} en esta empresa.</p>}
   <div className="pagination"><button className="secondary" disabled={!pages.length} onClick={()=>{setCursor(pages.at(-1));setPages(p=>p.slice(0,-1));}}>Anterior</button><span>10 registros por página</span><button className="secondary" disabled={!data.next_cursor} onClick={()=>{setPages(p=>[...p,cursor]);setCursor(data.next_cursor);}}>Siguiente</button></div></div>}
 </section>;
}
