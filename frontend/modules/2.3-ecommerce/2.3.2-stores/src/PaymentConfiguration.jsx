import EcommerceHelp from '../../src/EcommerceHelp.jsx';
import React, {useCallback, useEffect, useRef, useState} from 'react';
import FinanceIcon from '../../../2.2-finance/src/FinanceIcon.jsx';
import StatusBadge from '../../../../shared/status-badge/StatusBadge.jsx';
import LoadingState from '../../../../shared/loading-state/LoadingState.jsx';
import Toast from '../../../../shared/toast/Toast.jsx';
import { StoreLanguageFields, storeLanguagesFromForm } from './StoreLanguageFields.jsx';
import StoreTranslations from './StoreTranslations.jsx';
import './payment-configuration.css';

const call=(runtime,path,options={})=>runtime.request(runtime.api+path,{...options,headers:{'X-Tenant-Id':runtime.tenant,'Content-Type':'application/json',...(options.headers||{})}});
const value=(form,name)=>String(form.get(name)||'').trim();
const logoTypes=['image/jpeg','image/png','image/webp'];
async function uploadLogo(runtime,storeId,file){
  if(!logoTypes.includes(file.type)||file.size<1||file.size>2*1024*1024)throw new Error('INVALID_LOGO');
  const ticket=await call(runtime,`/v1/companies/${runtime.company}/stores/${storeId}/logo/upload-request`,{method:'POST',body:JSON.stringify({filename:file.name,content_type:file.type,size:file.size})});
  if(!ticket?.url||!ticket.upload?.url||!ticket.upload?.fields)throw new Error('INVALID_UPLOAD');
  const payload=new FormData();
  Object.entries(ticket.upload.fields).forEach(([key,item])=>payload.append(key,String(item)));
  payload.append('file',file);
  const response=await fetch(ticket.upload.url,{method:'POST',body:payload});
  if(!response.ok)throw new Error('UPLOAD_FAILED');
  return ticket.url;
}

export default function PaymentConfiguration({runtime}) {
  return <PaymentSession key={`${runtime.api}:${runtime.tenant}:${runtime.company}:${runtime.permissions.join(',')}`} runtime={runtime}/>;
}
const storeStatus = status => ({ACTIVE:'Activa',DRAFT:'Borrador',PAUSED:'Pausada'}[status] || status);
function PaymentSession({runtime}) {
  const [stores,setStores]=useState([]),[nodes,setNodes]=useState([]),[providers,setProviders]=useState([]),[domains,setDomains]=useState([]),[selected,setSelected]=useState(null),[creating,setCreating]=useState(false),[error,setError]=useState(''),[message,setMessage]=useState(''),[saving,setSaving]=useState(false),[deleting,setDeleting]=useState(false),[loading,setLoading]=useState(true),[loaded,setLoaded]=useState(false),[dirty,setDirty]=useState(false);
  const runtimeRef=useRef(runtime),alive=useRef(false),lock=useRef(false),request=useRef(0);
  runtimeRef.current=runtime;
  const writable=runtime.permissions.includes('digital_sales.ecommerce.write');
  const load=useCallback(async()=>{
    const id=++request.current,r=runtimeRef.current;
    setLoading(true);setError('');
    try{
      if(!r.company)throw new Error('Missing company');
      const [storeResult,nodeResult,providerResult]=await Promise.all([call(r,`/v1/companies/${r.company}/stores`),r.permissions.includes('operations.nodes.read')?call(r,`/v1/companies/${r.company}/nodes`):{items:[]},call(r,`/v1/companies/${r.company}/stores/payment-providers`)]);
      const rows=storeResult.items;
      if(!Array.isArray(rows))throw new Error('Invalid stores response');
      if(!Array.isArray(nodeResult.items))throw new Error('Invalid nodes response');
      if(!Array.isArray(providerResult.items))throw new Error('Invalid providers response');
      if(alive.current&&id===request.current){setStores(rows);setNodes(nodeResult.items.filter(node=>node.status!=='ARCHIVED'));setProviders(providerResult.items);setSelected(current=>rows.find(store=>store.id===current?.id)||rows.find(store=>store.id===r.store)||rows[0]||null);setLoaded(true);setDirty(false);}
    }catch{if(alive.current&&id===request.current){setLoaded(false);setError('No pudimos consultar las tiendas de esta empresa. Pulsa Actualizar para reintentar.');}}
    finally{if(alive.current&&id===request.current)setLoading(false);}
  },[]);
  useEffect(()=>{alive.current=true;void load();return()=>{alive.current=false;request.current++;};},[load]);
  useEffect(()=>{if(!dirty&&runtime.store)setSelected(current=>stores.find(item=>item.id===runtime.store)||current);},[runtime.store,stores,dirty]);
  useEffect(()=>{if(!selected){setDomains([]);return;}let active=true;call(runtime,`/v1/companies/${runtime.company}/stores/${selected.id}/domains`).then(data=>{if(active)setDomains(Array.isArray(data.items)?data.items:[]);}).catch(()=>{if(active)setError('No pudimos consultar el estado público del dominio.');});return()=>{active=false;};},[runtime,selected?.id]);
  useEffect(()=>{const warn=event=>{if(dirty){event.preventDefault();event.returnValue='';}};window.addEventListener('beforeunload',warn);return()=>window.removeEventListener('beforeunload',warn);},[dirty]);
  const discard=()=>!dirty||window.confirm('¿Descartar los cambios sin guardar?');
  async function createStore(event){
    event.preventDefault();if(!writable||lock.current)return;
    const form=new FormData(event.currentTarget),name=value(form,'name'),domain=value(form,'domain').toLowerCase(),nodeId=value(form,'nodeId');
    if(name.length<2||name.length>160)return setError('El nombre debe tener entre 2 y 160 caracteres.');
    if(!/^[a-z0-9.-]+$/.test(domain)||!domain.includes('.'))return setError('Indica un dominio válido, en minúsculas y sin protocolo.');
    if(!nodes.some(node=>node.id===nodeId))return setError('Selecciona un nodo activo de esta empresa.');
    lock.current=true;setSaving(true);setError('');setMessage('');
    try{
      const created=await call(runtime,`/v1/companies/${runtime.company}/stores`,{method:'POST',body:JSON.stringify({node_id:nodeId,domain,name,changes:{status:'DRAFT',configuration:{localization:storeLanguagesFromForm(form)}}})});
      if(!created?.id||created.status!=='DRAFT')throw new Error('Invalid store response');
      if(alive.current){setStores(rows=>[...rows,created].sort((a,b)=>a.name.localeCompare(b.name)));runtime.setStores?.(rows=>[...rows,created].sort((a,b)=>a.name.localeCompare(b.name)));await runtime.selectStore?.(created.id);setSelected(created);setCreating(false);setDirty(false);setMessage('Tienda creada en borrador. Configura pagos y entrega antes de activarla.');}
    }catch(reason){if(alive.current)setError(reason?.status===409?'Ya existe una tienda con ese dominio.':'No se pudo crear la tienda. Revisa el dominio, el nodo y tus permisos.');}
    finally{lock.current=false;if(alive.current)setSaving(false);}
  }
  async function save(event){
    event.preventDefault();if(!selected||!writable||lock.current)return;
    const form=new FormData(event.currentTarget),cash=form.has('cash'),mobile=form.has('mobile'),transfer=form.has('transfer'),posDelivery=form.has('posDelivery'),posPickup=form.has('posPickup'),stripe=form.has('provider-stripe'),paypal=form.has('provider-paypal');
    const stripeConnection=providers.find(item=>item.provider_code==='stripe');
    const detectedStripeMethods=Array.isArray(stripeConnection?.methods)?stripeConnection.methods:[];
    const paypalMethods={paypal:form.has('paypal-paypal')};
    if(paypal&&!paypalMethods.paypal)return setError('Activa el método PayPal para habilitarlo en esta tienda.');
    const stripeMethods=Object.fromEntries(detectedStripeMethods.map(method=>[method.code,form.has(`stripe-${method.code}`)]));
    if(stripeConnection&&stripe&&!Object.values(stripeMethods).some(Boolean))return setError('Selecciona al menos un método de cobro para Stripe.');
    const storeName=value(form,'storeName');
    if(storeName.length<2||storeName.length>120)return setError('El nombre de la tienda debe tener entre 2 y 120 caracteres.');
    const companyProfile={legal_name:value(form,'legalName'),trade_name:value(form,'tradeName'),tax_identifier:value(form,'taxIdentifier'),address:value(form,'fiscalAddress'),phone:value(form,'companyPhone'),email:value(form,'companyEmail'),logo_url:value(form,'companyLogo'),primary_color:value(form,'companyColor')};
    if(companyProfile.legal_name.length<2||companyProfile.legal_name.length>250)return setError('La razón social debe tener entre 2 y 250 caracteres.');
    if(companyProfile.email&&!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(companyProfile.email))return setError('Indica un correo válido para la empresa.');
    if(companyProfile.logo_url&&!/^https:\/\//.test(companyProfile.logo_url))return setError('El logo debe usar una dirección HTTPS.');
    const supportWhatsApp=value(form,'supportWhatsApp').replace(/[\s().-]/g,'');
    if(supportWhatsApp&&!/^\+[1-9][0-9]{6,14}$/.test(supportWhatsApp))return setError('Indica el WhatsApp de atención con prefijo internacional, por ejemplo +351912345678.');
    const customMethods=JSON.parse(value(form,'customMethods')||'[]').map(item=>({id:item.id,name:item.name.trim(),instructions:item.instructions.trim(),enabled:item.enabled}));
    if(mobile&&(!value(form,'mobileDocument')||!value(form,'mobilePhone')||!value(form,'mobileBankCode')))return setError('Completa documento, teléfono y código bancario del pago móvil.');
    if(transfer&&(!value(form,'transferDocument')||!value(form,'transferAccount')||!value(form,'transferBankCode')))return setError('Completa documento, cuenta y código bancario de la transferencia.');
    if(customMethods.some(item=>item.name.length<2||item.name.length>60||!item.instructions||item.instructions.length>500))return setError('Cada método agregado necesita un nombre (2 a 60 caracteres) e instrucciones para el comprador (hasta 500).');
    const paymentProviders={...(selected.configuration?.paymentProviders||{})};
    if(stripeConnection)paymentProviders.stripe={enabled:stripe,methods:stripeMethods};
    else delete paymentProviders.stripe;
    if(providers.some(item=>item.provider_code==='paypal'))paymentProviders.paypal={enabled:paypal,methods:paypalMethods};
    else delete paymentProviders.paypal;
    const discoveryProfile=value(form,'discoveryProfile')||'GENERAL';
    const discovery={...(selected.configuration?.discovery||{}),version:1,profile:discoveryProfile,homeTemplate:discoveryProfile==='GROCERY'?value(form,'discoveryHomeTemplate')||'STANDARD':'STANDARD'};
    const configuration={...(selected.configuration||{}),localization:storeLanguagesFromForm(form),customerSupport:{...(selected.configuration?.customerSupport||{}),whatsapp:supportWhatsApp||null},discovery,storefrontLayout:value(form,'storefrontLayout')||'standard',payments:{...(selected.configuration?.payments||{}),efectivo:cash,'al-recibir':cash,'pago-movil':mobile,transferencia:transfer,'punto-venta-entrega':posDelivery,'punto-venta-retiro':posPickup},paymentProviders,paymentDetails:{...(selected.configuration?.paymentDetails||{}),customMethods,mobilePayment:mobile?{document:value(form,'mobileDocument'),phone:value(form,'mobilePhone'),bankCode:value(form,'mobileBankCode'),bankName:value(form,'mobileBankName'),accountHolder:value(form,'mobileHolder')}:null,bankTransfer:transfer?{document:value(form,'transferDocument'),bankCode:value(form,'transferBankCode'),bankName:value(form,'transferBankName'),accountNumber:value(form,'transferAccount'),accountHolder:value(form,'transferHolder')}:null}};
    lock.current=true;setSaving(true);setError('');setMessage('');
    try{
      const logoFile=form.get('companyLogoFile');
      if(logoFile instanceof File&&logoFile.size)companyProfile.logo_url=await uploadLogo(runtime,selected.id,logoFile);
      const branding={...(selected.branding||{}),primaryColor:value(form,'storePrimaryColor'),secondaryColor:value(form,'storeSecondaryColor'),logoUrl:companyProfile.logo_url};
      const saved=await call(runtime,`/v1/companies/${runtime.company}/stores/${selected.id}`,{method:'PATCH',body:JSON.stringify({version:selected.version,name:storeName,changes:{configuration,branding},company_profile:companyProfile})});
      if(!saved?.id||!saved.version)throw new Error('Invalid store response');
      if(alive.current){setStores(rows=>rows.map(store=>store.id===saved.id?saved:store));setSelected(saved);setDirty(false);setMessage('Configuración e identidad visual guardadas.');}
      await runtime.refresh?.(true);
    }
    catch(reason){
      if(alive.current){
        const code=reason?.data?.error?.code;
        setError(code==='invalid_store_contact'
          ? 'Revisa el WhatsApp de atención: indica un teléfono válido con + y prefijo de país (por ejemplo, +351 para Portugal o +58 para Venezuela). Déjalo vacío si no quieres mostrar ayuda por WhatsApp.'
          : code==='invalid_store_localization'?'Revisa los idiomas y las traducciones de la tienda. Los idiomas habilitados deben incluir el idioma base y los textos personalizados no pueden superar 256 KB.'
          : reason?.message==='INVALID_LOGO'?'El logo debe ser JPG, PNG o WEBP y pesar como máximo 2 MB.':'No se pudo guardar. Revisa los datos y tus permisos. Si la tienda cambió, actualiza antes de reintentar.');
      }
    }
    finally{lock.current=false;if(alive.current)setSaving(false);}
  }
  async function deleteDraft(){
    if(!selected||selected.status!=='DRAFT'||!writable||lock.current)return;
    const confirmation=window.prompt(`Para eliminar definitivamente esta tienda, escribe exactamente: ${selected.name}`);
    if(confirmation===null)return;
    if(confirmation!==selected.name)return setError('El nombre escrito no coincide. La tienda no fue eliminada.');
    lock.current=true;setDeleting(true);setError('');setMessage('');
    try{
      await call(runtime,`/v1/companies/${runtime.company}/stores/${selected.id}`,{method:'DELETE',body:JSON.stringify({version:selected.version,confirmation})});
      const remaining=stores.filter(store=>store.id!==selected.id),next=remaining[0]||null;
      if(alive.current){setStores(remaining);setSelected(next);setDirty(false);setMessage('Tienda de prueba eliminada definitivamente.');}
      if(next)await runtime.selectStore?.(next.id);
      await runtime.refresh?.(true);
    }catch(reason){if(alive.current)setError(reason?.code==='store_not_empty'?'Esta tienda tiene actividad comercial y no puede eliminarse. Debes conservarla.':'No se pudo eliminar la tienda. Actualiza y vuelve a intentarlo.');}
    finally{lock.current=false;if(alive.current)setDeleting(false);}
  }
  async function requestDomain({domain,type}){
    if(!selected||selected.status!=='DRAFT'||!writable||lock.current)return;
    lock.current=true;setSaving(true);setError('');setMessage('');
    try{
      const requested=await call(runtime,`/v1/companies/${runtime.company}/stores/${selected.id}/domains`,{method:'PUT',body:JSON.stringify({domain,type,version:selected.version})});
      if(alive.current){setDomains([requested]);setDirty(false);setMessage('Dominio registrado. La tienda seguirá en borrador hasta completar DNS, certificado y publicación.');}
      await load();
    }catch(reason){if(alive.current)setError(reason?.status===409?'El dominio cambió o ya está utilizado. Actualiza antes de reintentar.':'No se pudo registrar el dominio. Revisa el formato y tus permisos.');}
    finally{lock.current=false;if(alive.current)setSaving(false);}
  }
  return <section className="canonical-module payment-config-module"><div className="page-heading"><div><nav className="supplier-breadcrumb"><span>E-commerce</span><span>/</span><span className="current">Operaciones</span></nav><h1>Configuración de tienda</h1><p className="supplier-subtitle">Administra la identidad visible y los métodos de pago de cada tienda.</p></div><div className="payment-page-actions"><EcommerceHelp runtime={runtime} tourKey={creating?"store-create":"stores"} version={2} steps={[
      {target:'.payment-config-module .operation-list',title:'Elige una tienda',text:'Consulta el dominio y la configuración de cada tienda de la empresa.'},
      ...(writable?[{target:'.payment-page-actions > .primary',title:'Crea una tienda',text:'Nueva tienda abre el formulario de alta. Indica el nombre, dominio y nodo inicial para guardar el borrador.'}]:[]),
      {target:'.payment-config-detail .node-form-heading',title:creating?'Alta de tienda':'Identidad y estado',text:creating?'Completa los campos requeridos y revisa el nodo inicial antes de crear.':'Comprueba el nombre, dominio y estado de la tienda elegida.'},
      {target:'.payment-domain-settings',title:'Dominio público',text:writable?'Consulta el estado del dominio. En borrador puedes registrar el dominio y su tipo de gestión.':'Consulta el dominio y su estado.'},
      {target:'input[name="storeName"]',title:'Identidad visible',text:'Revisa el nombre y los colores de la tienda.'},
      {target:'select[name="storefrontLayout"]',title:'Diseño y búsqueda',text:'Consulta el diseño y el perfil comercial. La portada adicional depende del diseño y perfil seleccionados.'},
      {target:'.payment-logo-field',title:'Datos fiscales y logo',text:'Revisa los datos de la empresa que figuran en los documentos y el logo asociado.'},
      {target:'.payment-accordion summary',title:'Métodos de pago',text:writable?'Abre cada método para revisar y configurar las opciones disponibles. Los proveedores conectados dependen de su estado en NEXUS.':'Abre cada método para consultar su configuración.'},
      ...(writable?[{target:'.payment-form-actions',title:'Guarda o descarta',text:'Guarda la configuración, cancela el alta o descarta cambios. Eliminar borrador solo aparece cuando la tienda admite esa acción.'}]:[])
    ]}/><button className="ops-button primary" disabled={!writable||!runtime.permissions.includes('operations.nodes.read')||loading||saving} onClick={()=>{if(discard()){setCreating(true);setSelected(null);setDirty(false);setError('');setMessage('');}}}>+ Nueva tienda</button><button className="ops-button secondary" disabled={loading||saving} onClick={()=>{if(discard()){runtime.invalidateReads?.();void load();}}}>{loading?'Actualizando…':'Actualizar'}</button></div></div>
    <Toast message={error} tone="error" onClose={()=>setError('')}/><Toast message={!error&&message} tone="success" onClose={()=>setMessage('')}/>
    <div className="operation-master-detail"><aside className="panel operation-list"><header><div><h2>Tiendas</h2><p>{loaded&&!loading?`${stores.length} ${stores.length===1?'tienda disponible':'tiendas disponibles'}`:'Opciones de cobro por tienda'}</p></div></header>
      {loading?<LoadingState label="Cargando tiendas…"/>:loaded?stores.length?stores.map(store=><button type="button" key={store.id} disabled={saving} aria-pressed={selected?.id===store.id} className={`operation-list-item ${selected?.id===store.id?'selected':''}`} onClick={()=>{if(selected?.id===store.id||!discard())return;void runtime.selectStore?.(store.id);setSelected(store);setDirty(false);setError('');setMessage('');}}><span className="ops-row-icon"><FinanceIcon name="location"/></span><span className="payment-store-name"><strong>{store.name}</strong><small>{store.domain}</small></span><span className="row-action"><StatusBadge status={store.status}>{storeStatus(store.status)}</StatusBadge><span aria-hidden="true">›</span></span></button>):<div className="operation-empty"><h3>Aún no hay tiendas en esta empresa</h3><p>Cuando exista una tienda, podrás configurar aquí sus métodos de pago.</p></div>:<div className="operation-empty"><p>La lista de tiendas no está disponible.</p></div>}
      </aside><div className="panel operation-detail payment-config-detail">{loaded&&!loading&&creating?<CreateStoreForm nodes={nodes} saving={saving} onSubmit={createStore} onCancel={()=>{setCreating(false);setSelected(stores[0]||null);setError('');}}/>:loaded&&!loading&&selected?<PaymentForm key={`${selected.id}:${selected.version}`} store={selected} domains={domains} providers={providers} writable={writable} saving={saving||deleting} deleting={deleting} onDelete={deleteDraft} onDomain={requestDomain} onSubmit={save} onChange={()=>setDirty(true)} onReset={event=>{if(!discard())event.preventDefault();else setDirty(false);}}/>:<div className="operation-empty"><span className="ops-row-icon"><FinanceIcon name="invoice"/></span><h2>{loading?'Consultando tiendas':loaded&&!stores.length?'Configura los cobros de tu tienda':'Métodos de pago por tienda'}</h2><p>{loading?'En cuanto termine la carga verás aquí su configuración.':loaded?'Elige una tienda de la lista para revisar las opciones que verá el comprador.':'Actualiza la lista para consultar la configuración.'}</p></div>}</div></div>
  </section>;
}

function CreateStoreForm({nodes,saving,onSubmit,onCancel}){
  return <form onSubmit={onSubmit}><header className="node-form-heading"><div><small>NUEVA TIENDA</small><h2>Crear tienda en borrador</h2><p>El nodo inicial aporta inventario y retiro. Podrás publicar otros nodos desde Entrega por tienda.</p></div><StatusBadge status="DRAFT">Borrador</StatusBadge></header>
    <fieldset disabled={saving}><legend>Identidad y operación inicial</legend><div className="payment-fields"><Field name="name" label="Nombre de la tienda *" placeholder="Salas Correia QA" minLength={2} maxLength={160} required/><Field name="domain" label="Dominio de prueba *" placeholder="qa.salascorreia.pt" pattern="[a-z0-9.-]+" required/><label className="payment-field-wide">Nodo inicial *<select name="nodeId" required defaultValue=""><option value="" disabled>Selecciona un nodo</option>{nodes.map(node=><option key={node.id} value={node.id}>{node.name} · {node.code}</option>)}</select><small>La tienda puede publicar combinaciones adicionales de método y nodo después de crearla.</small></label></div></fieldset>
    <fieldset disabled={saving}><legend>Idiomas</legend><StoreLanguageFields /></fieldset>
    {!nodes.length?<p className="notice error">No hay nodos disponibles. Crea o restaura un nodo antes de registrar la tienda.</p>:null}
    <div className="payment-form-actions"><button type="button" className="ops-button secondary" disabled={saving} onClick={onCancel}>Cancelar</button><button className="ops-button primary" disabled={saving||!nodes.length}>{saving?'Creando…':'Crear en borrador'}</button></div>
  </form>;
}

const initialFlags=config=>({cash:config.payments?.efectivo!==false&&config.payments?.['al-recibir']!==false,mobile:config.payments?.['pago-movil']===true,transfer:config.payments?.transferencia===true,posDelivery:config.payments?.['punto-venta-entrega']===true,posPickup:config.payments?.['punto-venta-retiro']===true,paypal:config.paymentProviders?.paypal?.enabled===true,paypalMethods:{...(config.paymentProviders?.paypal?.methods||{})},stripe:config.paymentProviders?.stripe?.enabled===true,stripeMethods:{...(config.paymentProviders?.stripe?.methods||{})}});
const initialCustom=config=>Array.isArray(config.paymentDetails?.customMethods)?config.paymentDetails.customMethods:[];
function PaymentForm({store,domains,providers,writable,saving,deleting,onDelete,onDomain,onSubmit,onChange,onReset}){
  const config=store.configuration||{},mobile=config.paymentDetails?.mobilePayment||{},transfer=config.paymentDetails?.bankTransfer||{};
  const company=store.company_profile||{};
  const [translationRevision,setTranslationRevision]=useState(0);
  const [storefrontLayout,setStorefrontLayout]=useState(config.storefrontLayout||'standard');
  const [discoveryProfile,setDiscoveryProfile]=useState(config.discovery?.profile||'GENERAL');
  const showHomeTemplate=storefrontLayout==='standard'&&discoveryProfile==='GROCERY';
  const [active,setActive]=useState(()=>initialFlags(config)),[custom,setCustom]=useState(()=>initialCustom(config)),[added,setAdded]=useState('');
  const toggle=key=>event=>setActive(current=>({...current,[key]:event.target.checked}));
  const changeCustom=(id,patch)=>{setCustom(rows=>rows.map(row=>row.id===id?{...row,...patch}:row));onChange();};
  const add=()=>{const id=`m-${Date.now().toString(36)}`;setCustom(rows=>[...rows,{id,name:'',instructions:'',enabled:true}]);setAdded(id);onChange();};
  const reset=event=>{onReset(event);if(!event.defaultPrevented){setTranslationRevision(value=>value+1);setActive(initialFlags(config));setCustom(initialCustom(config));setStorefrontLayout(config.storefrontLayout||'standard');setDiscoveryProfile(config.discovery?.profile||'GENERAL');}};
  const stripeConnection=providers.find(item=>item.provider_code==='stripe');
  const paypalConnection=providers.find(item=>item.provider_code==='paypal');
  return <form onSubmit={onSubmit} onChange={onChange} onReset={reset}><header className="node-form-heading"><div><small>CONFIGURACIÓN DE TIENDA</small><h2>{store.name}</h2><p>{store.domain}</p></div><StatusBadge status={store.status}>{storeStatus(store.status)}</StatusBadge></header>
    <DomainSettings store={store} domain={domains.find(item=>item.primary)||domains[0]} writable={writable} saving={saving} onSave={onDomain}/>
    <fieldset disabled={!writable||saving}><legend>Idiomas</legend><StoreLanguageFields configuration={config} domain={store.domain} /></fieldset>
    <fieldset disabled={!writable||saving}><legend>Traducciones del Storefront</legend><details><summary>Editar y traducir textos</summary><StoreTranslations key={translationRevision} configuration={config} domain={store.domain} /></details></fieldset>
    <fieldset disabled={!writable||saving}><legend>Identidad visible</legend><div className="payment-fields"><label className="payment-field-wide">Nombre de la tienda<input name="storeName" defaultValue={store.name} minLength={2} maxLength={120} required/><small>Se muestra en la cabecera del Storefront.</small></label><Field name="storePrimaryColor" label="Color principal" defaultValue={store.branding?.primaryColor||company.primary_color||'#0758b3'} type="color"/><Field name="storeSecondaryColor" label="Color secundario" defaultValue={store.branding?.secondaryColor||'#ffcf5a'} type="color"/></div></fieldset>
    <fieldset disabled={!writable||saving}><legend>Atención al cliente</legend><div className="payment-fields"><label className="payment-field-wide">WhatsApp para ayuda con pedidos<input name="supportWhatsApp" type="tel" autoComplete="tel" maxLength={40} defaultValue={config.customerSupport?.whatsapp||''} placeholder="+351912345678"/><small>Número público de esta tienda, con prefijo internacional. Se muestra en el detalle del pedido. Déjalo vacío para ocultar el botón.</small></label></div></fieldset>
    <fieldset disabled={!writable||saving}><legend>Diseño y descubrimiento del catálogo</legend><div className="payment-fields">
      <label>Diseño del sitio<select name="storefrontLayout" value={storefrontLayout} onChange={event=>setStorefrontLayout(event.target.value)}><option value="standard">Estándar</option><option value="salas-correia">Salas Correia</option></select></label>
      <label>Perfil comercial<select name="discoveryProfile" value={discoveryProfile} onChange={event=>setDiscoveryProfile(event.target.value)}><option value="GENERAL">General</option><option value="GROCERY">Supermercado y alimentos</option><option value="AUTOMOTIVE">Automotriz y repuestos</option><option value="PHARMACY">Farmacia y cuidado</option><option value="HARDWARE">Ferretería y construcción</option><option value="FASHION">Moda y accesorios</option><option value="CUSTOM">Personalizado</option></select><small>Amplía búsquedas como “antojos” o “mantenimiento” únicamente dentro del sector elegido.</small></label>
      <label style={showHomeTemplate ? undefined : {display:'none'}}>Portada<select name="discoveryHomeTemplate" defaultValue={config.discovery?.homeTemplate||'STANDARD'}><option value="STANDARD">Estándar y neutral</option><option value="GROCERY_QUICK_SHOPPING">Compra rápida de supermercado</option></select></label>
    </div></fieldset>
    <fieldset disabled={!writable||saving}><legend>Datos fiscales y documentos</legend><p className="payment-fieldset-help">Información legal de la empresa activa. Se utiliza en facturas y comprobantes, sin duplicarse por tienda.</p><div className="payment-fields">
      <Field name="legalName" label="Razón social *" defaultValue={company.legal_name} required maxLength={250}/><Field name="tradeName" label="Nombre comercial" defaultValue={company.trade_name} maxLength={250}/>
      <Field name="taxIdentifier" label="Identificación fiscal" defaultValue={company.tax_identifier} maxLength={100} placeholder="RIF, NIF, NIPC, VAT u otro identificador"/><Field name="companyPhone" label="Teléfono" defaultValue={company.phone} maxLength={40}/>
      <label className="payment-field-wide">Dirección fiscal<textarea name="fiscalAddress" defaultValue={company.address||''} maxLength={500} rows={3}/></label>
      <Field name="companyEmail" label="Correo" defaultValue={company.email} type="email" maxLength={254}/><Field name="companyColor" label="Color corporativo" defaultValue={company.primary_color||'#0758b3'} type="color"/>
      <LogoField initialUrl={company.logo_url||store.branding?.logoUrl||''}/>
    </div></fieldset>
    <fieldset disabled={!writable||saving}><legend>Métodos de pago</legend>
      {stripeConnection?<ProviderPaymentToggle code="stripe" name="Stripe" connection={stripeConnection} checked={active.stripe} methods={active.stripeMethods} onProviderChange={event=>{toggle('stripe')(event);onChange();}} onMethodChange={(code,enabled)=>{setActive(current=>({...current,stripeMethods:{...current.stripeMethods,[code]:enabled}}));onChange();}}/>:null}
      {paypalConnection?<ProviderPaymentToggle code="paypal" name="PayPal sandbox" connection={paypalConnection} checked={active.paypal} methods={active.paypalMethods} onProviderChange={event=>{toggle('paypal')(event);onChange();}} onMethodChange={(code,enabled)=>{setActive(current=>({...current,paypalMethods:{...current.paypalMethods,[code]:enabled}}));onChange();}}/>:null}
      <Accordion title="Pago al recibir" detail="Efectivo durante la entrega." active={active.cash}><PaymentToggle name="cash" title="Activar pago al recibir" detail="El comprador paga en efectivo cuando recibe su pedido." checked={active.cash} onChange={toggle('cash')}/></Accordion>
      <Accordion title="Punto de venta" detail="Pago con tarjeta en el punto de venta." active={active.posDelivery||active.posPickup}><PaymentToggle name="posDelivery" title="Pago al entregar" detail="Se cobra con el punto de venta al entregar el pedido." checked={active.posDelivery} onChange={toggle('posDelivery')}/><PaymentToggle name="posPickup" title="Pago al retirar" detail="Se cobra cuando el cliente retira en tienda. El comprador lo verá cuando la tienda ofrezca retiro." checked={active.posPickup} onChange={toggle('posPickup')}/></Accordion>
      <Accordion title="Pago móvil" detail="Publica los datos del receptor configurado." active={active.mobile}><PaymentToggle name="mobile" title="Activar pago móvil" detail="El comprador indica la referencia del pago." checked={active.mobile} onChange={toggle('mobile')}/><div className="payment-fields"><Field name="mobileDocument" label="Documento" defaultValue={mobile.document}/><Field name="mobilePhone" label="Teléfono" defaultValue={mobile.phone}/><Field name="mobileBankCode" label="Código bancario" defaultValue={mobile.bankCode}/><Field name="mobileBankName" label="Banco" defaultValue={mobile.bankName}/><Field name="mobileHolder" label="Titular" defaultValue={mobile.accountHolder}/></div></Accordion>
      <Accordion title="Transferencia bancaria" detail="Publica la cuenta bancaria de la tienda." active={active.transfer}><PaymentToggle name="transfer" title="Activar transferencia" detail="El comprador indica la referencia de la transferencia." checked={active.transfer} onChange={toggle('transfer')}/><div className="payment-fields"><Field name="transferDocument" label="Documento" defaultValue={transfer.document}/><Field name="transferBankCode" label="Código bancario" defaultValue={transfer.bankCode}/><Field name="transferBankName" label="Banco" defaultValue={transfer.bankName}/><Field name="transferAccount" label="Número de cuenta" defaultValue={transfer.accountNumber}/><Field name="transferHolder" label="Titular" defaultValue={transfer.accountHolder}/></div></Accordion>
      {custom.map(item=><Accordion key={item.id} title={item.name.trim()||'Nuevo método de pago'} detail="Pide referencia y se verifica manualmente." active={item.enabled} defaultOpen={item.id===added}><label className="ops-switch-row"><span><strong>Activar este método</strong><small>Se muestra en el checkout con tus instrucciones.</small></span><span className="ops-switch"><input type="checkbox" role="switch" checked={item.enabled} onChange={event=>changeCustom(item.id,{enabled:event.target.checked})}/><i aria-hidden="true"/></span></label><div className="payment-fields payment-custom-fields"><label>Nombre<input value={item.name} maxLength={60} placeholder="Ej. Zelle" onChange={event=>changeCustom(item.id,{name:event.target.value})}/></label><label className="payment-field-wide">Instrucciones para el comprador<textarea value={item.instructions} maxLength={500} rows={3} placeholder="Datos de la cuenta o pasos para pagar" onChange={event=>changeCustom(item.id,{instructions:event.target.value})}/></label></div><button type="button" className="ops-button secondary payment-remove" onClick={()=>{setCustom(rows=>rows.filter(row=>row.id!==item.id));onChange();}}>Quitar método</button></Accordion>)}
      <input type="hidden" name="customMethods" value={JSON.stringify(custom)}/>
      {custom.length<10?<button type="button" className="ops-button secondary payment-add" onClick={add}>+ Agregar método de pago</button>:<p className="payment-limit">Puedes tener hasta 10 métodos agregados.</p>}
    </fieldset>{writable?<div className="payment-form-actions">{store.status==='DRAFT'?<button type="button" className="ops-button secondary payment-delete-store" disabled={saving} onClick={onDelete}>{deleting?'Eliminando…':'Eliminar definitivamente'}</button>:null}<span className="payment-form-spacer"/><button type="reset" className="ops-button secondary" disabled={saving}>Descartar</button><button className="ops-button primary" disabled={saving}>{saving&&!deleting?'Guardando…':'Guardar cambios'}</button></div>:<p>Acceso de solo lectura.</p>}</form>;
}
const domainStatus=status=>({DRAFT:'Sin publicar',DNS_PENDING:'DNS pendiente',CERTIFICATE_PENDING:'Certificado pendiente',PUBLISHING:'Publicando',READY:'Lista para activar',ACTIVE:'Activa',REMOVING:'Retirando',REMOVED:'Retirada',FAILED:'Requiere atención'}[status]||status);
function DomainSettings({store,domain,writable,saving,onSave}){
  const [value,setValue]=useState(domain?.domain||store.domain||''),[type,setType]=useState(domain?.type||'CUSTOM');
  const editable=writable&&store.status==='DRAFT';
  return <fieldset className="payment-domain-settings" disabled={!editable||saving}><legend>Dominio público</legend><div className="payment-domain-heading"><p className="payment-fieldset-help">Guardar el dominio no activa la tienda. DNS, certificado y publicación deben quedar listos antes de activarla.</p><StatusBadge status={domain?.status==='ACTIVE'?'ACTIVE':'INACTIVE'}>{domainStatus(domain?.status||'DRAFT')}</StatusBadge></div><div className="payment-fields"><label>Dominio<input name="storeDomain" value={value} onChange={event=>setValue(event.target.value.trim().toLowerCase().replace(/^https?:\/\//,'').replace(/\/$/,''))} placeholder="chacao.tumandaito.com" pattern="[a-z0-9.-]+" required/></label><label>Gestión<select value={type} onChange={event=>setType(event.target.value)}><option value="MANAGED_SUBDOMAIN">Subdominio administrado</option><option value="CUSTOM">Dominio externo</option></select></label></div>{domain?.last_error?<p className="notice error">{domain.last_error}</p>:null}{editable?<button type="button" className="ops-button secondary" disabled={saving||value===domain?.domain} onClick={()=>onSave({domain:value,type})}>Registrar dominio</button>:null}</fieldset>;
}
function Accordion({title,detail,active,defaultOpen=false,children}){return <details className="payment-accordion" open={defaultOpen}><summary><span className="payment-accordion-title"><strong>{title}</strong><small>{detail}</small></span><StatusBadge status={active?'ACTIVE':'INACTIVE'}>{active?'Activo':'Inactivo'}</StatusBadge><span className="payment-accordion-chevron" aria-hidden="true">›</span></summary><div className="payment-accordion-body">{children}</div></details>;}
function PaymentToggle({name,title,detail,checked,onChange}){return <label className="ops-switch-row"><span><strong>{title}</strong><small>{detail}</small></span><span className="ops-switch"><input type="checkbox" role="switch" name={name} checked={checked} onChange={onChange}/><i aria-hidden="true"/></span></label>;}
function ProviderPaymentToggle({code,name,connection,checked,methods,onProviderChange,onMethodChange}){const available=connection?.status==='CONNECTED'&&connection?.charges_enabled===true,options=Array.isArray(connection?.methods)?connection.methods:[];return <Accordion title={name} detail="Proveedor conectado mediante NEXUS." active={checked&&available}><label className="ops-switch-row"><span><strong>Habilitar {name} en esta tienda</strong><small>{available?'La cuenta está conectada y admite cobros.':'Conecta y activa la cuenta en NEXUS antes de publicarla.'}</small></span><span className="ops-switch"><input type="checkbox" role="switch" name={`provider-${code}`} checked={checked&&available} disabled={!available} onChange={onProviderChange}/><i aria-hidden="true"/></span></label>{available&&checked?<div className="payment-provider-methods"><p className="payment-fieldset-help">Elige qué opciones puede ofrecer {name} en esta tienda.</p>{options.map(method=><label className="ops-switch-row" key={method.code}><span><strong>{method.label}</strong><small>{method.settlement==='asynchronous'?'El pedido espera la confirmación del proveedor.':'Confirmación inmediata mediante webhook firmado.'}</small></span><span className="ops-switch"><input type="checkbox" role="switch" name={`${code}-${method.code}`} checked={methods[method.code]===true} onChange={event=>onMethodChange(method.code,event.target.checked)}/><i aria-hidden="true"/></span></label>)}</div>:null}</Accordion>;}
function Field({name,label,defaultValue,...props}){return <label>{label}<input name={name} defaultValue={defaultValue||''} {...props}/></label>;}
function LogoField({initialUrl}){
  const [preview,setPreview]=useState(initialUrl);
  useEffect(()=>()=>{if(preview.startsWith('blob:'))URL.revokeObjectURL(preview);},[preview]);
  const choose=event=>{const file=event.target.files?.[0];if(!file)return;setPreview(current=>{if(current.startsWith('blob:'))URL.revokeObjectURL(current);return URL.createObjectURL(file);});};
  return <label className="payment-field-wide payment-logo-field">Logo de la empresa<span className="payment-logo-control">{preview?<img src={preview} alt="Vista previa del logo de la empresa"/>:<span className="payment-logo-empty">Sin logo</span>}<span><input name="companyLogoFile" type="file" accept="image/jpeg,image/png,image/webp" onChange={choose}/><small>JPG, PNG o WEBP. Máximo 2 MB. Al guardar se almacenará su URL pública.</small></span></span><input name="companyLogo" type="hidden" value={initialUrl}/></label>;
}
