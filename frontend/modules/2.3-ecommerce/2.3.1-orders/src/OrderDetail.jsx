import React, { useState } from 'react';
import EcommerceHelp from '../../src/EcommerceHelp.jsx';
import { MODULES } from '../../../../shared/module-launcher/module-launcher.mjs';
import { useCommerceHref } from '../../../../app-shell/src/CommerceDetailLinks.jsx';
import { FLOW, NEXT, dateTime, eventReasonLabel, handoffFor, money, operationalHistory, paymentMethodLabel, paymentStatusLabel, statusLabel } from './orderView.js';
import FinanceIcon from '../../../2.2-finance/src/FinanceIcon.jsx';
import StatusBadge from '../../../../shared/status-badge/StatusBadge.jsx';
import './order-detail.css';
import {OrderInvoicePreview, OrderNotesPreview} from './OrderDemoActions.jsx';
import DeliveryReceipt from './DeliveryReceipt.jsx';
import OrderReturns from './OrderReturns.jsx';
import OrderAccordion from './OrderAccordion.jsx';
import ManualPaymentReview from './ManualPaymentReview.jsx';

const fieldLabels={name:'Nombre',email:'Correo',phone:'Teléfono',document:'Documento',company:'Empresa',recipient:'Recibe',address:'Dirección',address_line_1:'Dirección',address_line_2:'Complemento',city:'Ciudad',state:'Estado',postal_code:'Código postal',country:'País',reference:'Referencia',transaction_id:'Transacción',bank:'Banco',paymentDate:'Fecha del pago',reviewed_at:'Revisado el',refunded_at:'Reembolsado el',refund_reference:'Referencia del reembolso',credit_note_number:'Nota de crédito',instructions:'Instrucciones del método'};
const snapshotValue=(key,value)=>/(?:^|_)at$/.test(key)&&!Number.isNaN(Date.parse(value))?dateTime(value):String(value);
function SnapshotFields({value,exclude=[]}){const fields=Object.entries(value||{}).filter(([key,item])=>!exclude.includes(key)&&!/(^id$|_id$|uuid|customer.?id)/i.test(key)&&item!=null&&item!==''&&typeof item!=='object'&&!/^[0-9a-f]{8}-[0-9a-f-]{27}$/i.test(String(item)));return fields.length?<dl className="snapshot-fields">{fields.map(([key,item])=><div key={key}><dt>{fieldLabels[key]||key.replaceAll('_',' ')}</dt><dd>{snapshotValue(key,item)}</dd></div>)}</dl>:null}

const paymentKeys=['method','status','provider','paid_at','currency','amount','amounts_by_currency','reference','exchangeRate','exchangeRateSource','exchangeRateEffectiveDate','paymentDate','referenceFormat','methodId','name','review_owner','customerBank','customerReportStatus','reported_at','format'];
const deliveryKeys=['address','address_line_1','zone','label','latitude','longitude'];
const decimal=value=>new Intl.NumberFormat('es-VE',{maximumFractionDigits:4}).format(Number(value));
function PaymentDetails({payment}) {
  const currency = payment.currency || 'USD';
  const legacy = Object.entries(payment).filter(([key]) => /^amount[A-Z]{3}$/.test(key));
  const amounts = payment.amounts_by_currency ?? Object.fromEntries(
    legacy.map(([key, value]) => [key.slice('amount'.length), value]),
  );
  const amount = payment.amount ?? amounts[currency];
  const date = value => new Intl.DateTimeFormat('es-VE', {
    dateStyle: 'medium', timeZone: 'UTC',
  }).format(new Date(`${value}T00:00:00Z`));
  return <><dl className="snapshot-fields">
    {amount != null && <div><dt>Monto pagado</dt><dd>{money(amount,currency)}</dd></div>}
    {amounts.USD != null && currency !== 'USD' && <div><dt>Equivalente en dólares</dt><dd>{money(amounts.USD,'USD')}</dd></div>}
    {amounts.VES != null && currency !== 'VES' && <div><dt>Equivalente en bolívares</dt><dd>{money(amounts.VES,'VES')}</dd></div>}
    {['transfer','bank_transfer','mobile','mobile_payment','custom'].includes(payment.method) && ['PENDING_PAYMENT','PENDING_VERIFICATION'].includes(payment.status) ? <div><dt>Declaración del cliente</dt><dd>{payment.reference ? 'Pago comunicado · pendiente de revisión' : 'Pendiente de pago del cliente'}</dd></div> : null}
    {payment.customerBank && <div><dt>Banco de origen</dt><dd>{payment.customerBank}</dd></div>}
    {payment.customerReportStatus === 'REPORTED' && <div><dt>Aviso del cliente</dt><dd>Pago comunicado</dd></div>}
    {payment.reported_at && <div><dt>Pago comunicado el</dt><dd>{dateTime(payment.reported_at)}</dd></div>}
    {payment.reference && <div><dt>Referencia</dt><dd>{payment.reference}</dd></div>}
    {payment.recipient?.schemaVersion===2?<><div><dt>Titular de la cuenta</dt><dd>{payment.recipient.accountHolder}</dd></div><div><dt>Datos bancarios</dt><dd className="od-bank-details">{payment.recipient.accountDetails}</dd></div></>:null}
    {payment.exchangeRate && <div><dt>Tasa de cambio</dt><dd>{decimal(payment.exchangeRate)} VES/USD</dd></div>}
    {payment.exchangeRateEffectiveDate && <div><dt>Fecha de la tasa</dt><dd>{date(payment.exchangeRateEffectiveDate)}</dd></div>}
    {payment.paymentDate && <div><dt>Fecha del pago</dt><dd>{date(payment.paymentDate)}</dd></div>}
    {!payment.paymentDate && payment.paid_at && <div><dt>Fecha del pago</dt><dd>{dateTime(payment.paid_at)}</dd></div>}
    {(payment.fieldDefinitions||[]).map(field=>payment.fields?.[field.id] ? <div key={field.id}><dt>{field.label}</dt><dd>{payment.fields[field.id]}</dd></div>:null)}
  </dl><SnapshotFields value={payment} exclude={[...paymentKeys, ...legacy.map(([key]) => key)]}/></>;
}
function DeliveryDetails({delivery}){return <><dl className="snapshot-fields">{delivery.label&&<div><dt>Tipo de dirección</dt><dd>{delivery.label}</dd></div>}{delivery.zone&&<div><dt>Zona</dt><dd>{delivery.zone}</dd></div>}{delivery.latitude!=null&&delivery.longitude!=null&&<div><dt>Ubicación</dt><dd>Ubicación registrada</dd></div>}</dl><SnapshotFields value={delivery} exclude={deliveryKeys}/></>}

function Progress({ status }) {
  const current = FLOW.indexOf(status);
  return <div className="od-stepper" aria-label={`Progreso: ${statusLabel(status)}`}>
    {FLOW.map((step, index) => <div className={index <= current ? 'complete' : ''} key={step}><span>{index < current ? <FinanceIcon name="check"/> : index + 1}</span><small>{statusLabel(step)}</small></div>)}
  </div>;
}

function OrderHistory({ history = [], attempts = [], returns = [], payment = {}, refundRequired = false }) {
  const detailHref = useCommerceHref();
  const events=operationalHistory(history,attempts,returns);
  const returnLabels={REQUESTED:'Solicitada',AUTHORIZED:'Autorizada',REJECTED:'Rechazada',RECEIVED:'Recibida',COMPLETED:'Completada'};
  return <OrderAccordion className="od-history" title="Historial del pedido" description="Cronología consolidada de Pedidos, Finanzas, Preparación, Rutas y Devoluciones">
    {events.length ? <ol>{events.map(event => <li key={event.id}><span className="od-history-marker" aria-hidden="true"/><div><div className="od-history-heading"><StatusBadge status={event.status}>{event.reason==='ORDER_REFUNDED'?'Reembolsado':event.source==='routes'?(event.status==='DELIVERED'?'Entregado':'No entregado'):event.source==='returns'?(returnLabels[event.status]||'Devolución'):statusLabel(event.status)}</StatusBadge><time dateTime={event.created_at}>{dateTime(event.created_at)}</time></div><p>{eventReasonLabel(event.reason,event.status)}</p>{event.detail&&<small>{event.detail}</small>}{event.reason==='PAYMENT_VALIDATED'&&payment.reference?<small>Referencia de pago: {payment.reference} · {paymentMethodLabel(payment.method,payment)}</small>:null}{event.status==='CANCELLED'&&event.reason!=='ORDER_REFUNDED'&&refundRequired?<small>Pago validado previamente · Reembolso pendiente en Finanzas</small>:null}{event.route_id?<small>{event.reason==='ROUTE_STARTED'?'Ruta operativa':'Evidencia de Rutas'} · <a href={detailHref('routes',event.route_id)}>Ruta #{event.route_id.slice(-6).toUpperCase()}</a></small>:null}<small>Realizado por {event.actor_name||'Usuario autorizado'}</small></div></li>)}</ol>
      : <p className="od-history-empty">No hay cambios de estado registrados.</p>}
  </OrderAccordion>;
}

function DeliveryAttempts({ order, companyProfile, attempts = [] }) {
  const detailHref = useCommerceHref();
  if (!attempts.length) return null;
  return <OrderAccordion className="od-deliveries" title="Intentos de entrega" description="Evidencia registrada por Rutas">
    <ol>{attempts.map((attempt, index) => {
      const evidence=attempt.evidence||{},delivered=attempt.status==='DELIVERED';
      return <li key={`${attempt.route_id}-${attempt.updated_at||index}`}><div><StatusBadge status={delivered?'DELIVERED':'FAILED'}>{delivered?'Entregado':'No entregado'}</StatusBadge><time dateTime={attempt.updated_at}>{dateTime(attempt.updated_at)}</time></div>
        <dl><div><dt>Ruta</dt><dd><a href={detailHref('routes',attempt.route_id)}>Ruta #{attempt.route_id.slice(-6).toUpperCase()}</a></dd></div>{attempt.stop_sequence!=null?<div><dt>Parada</dt><dd>Parada {attempt.stop_sequence}</dd></div>:null}{attempt.driver_name?<div><dt>Repartidor</dt><dd>{attempt.driver_name}</dd></div>:null}{evidence.reason?<div><dt>Motivo</dt><dd>{evidence.reason}</dd></div>:null}<div><dt>Observaciones</dt><dd>{evidence.observations||evidence.notes||'Sin observaciones registradas'}</dd></div>{evidence.recorded_at?<div><dt>Registrado</dt><dd>{dateTime(evidence.recorded_at)}</dd></div>:null}{evidence.latitude!=null&&evidence.longitude!=null?<div><dt>Coordenadas</dt><dd>{decimal(evidence.latitude)}, {decimal(evidence.longitude)}</dd></div>:null}{evidence.accuracy_meters!=null?<div><dt>Precisión GPS</dt><dd>{decimal(evidence.accuracy_meters)} m</dd></div>:null}{evidence.distance_meters!=null?<div><dt>Distancia al destino</dt><dd>{decimal(evidence.distance_meters)} m</dd></div>:null}</dl>{delivered?<DeliveryReceipt order={order} attempt={attempt} companyProfile={companyProfile}/>:null}
      </li>;
    })}</ol>
  </OrderAccordion>;
}

function AddressCorrection({ order, correctAddress }) {
  const delivery=order.delivery_snapshot||{},[open,setOpen]=useState(false),[saving,setSaving]=useState(false);
  const [form,setForm]=useState({address:delivery.address||delivery.address_line_1||'',latitude:delivery.latitude??'',longitude:delivery.longitude??'',reason:''});
  const submit=async event=>{event.preventDefault();setSaving(true);const saved=await correctAddress({address:form.address.trim(),latitude:Number(form.latitude),longitude:Number(form.longitude),reason:form.reason.trim()});setSaving(false);if(saved)setOpen(false);};
  if(!['PENDING','CONFIRMED','PREPARING','READY'].includes(order.status)||order.route_ref)return null;
  if(!open)return <button type="button" className="od-button secondary full" onClick={()=>setOpen(true)}>Corregir dirección</button>;
  return <form className="od-address-correction" onSubmit={submit}><p>Corrige la ubicación operativa de este pedido. La libreta del cliente no cambia.</p><label>Dirección<textarea className="od-address-field" required minLength="5" maxLength="500" rows="3" value={form.address} onChange={event=>setForm({...form,address:event.target.value})}/></label><div><label>Latitud<input required type="number" min="-90" max="90" step="any" value={form.latitude} onChange={event=>setForm({...form,latitude:event.target.value})}/></label><label>Longitud<input required type="number" min="-180" max="180" step="any" value={form.longitude} onChange={event=>setForm({...form,longitude:event.target.value})}/></label></div><small>Usa coordenadas reales del destino; no se generan valores automáticos.</small><label>Motivo de la corrección<textarea required minLength="3" maxLength="500" rows="4" value={form.reason} onChange={event=>setForm({...form,reason:event.target.value})}/></label><div className="od-address-actions"><button type="button" className="od-button secondary" onClick={()=>setOpen(false)}>Cancelar</button><button type="submit" className="od-button primary" disabled={saving}>{saving?'Guardando…':'Guardar corrección'}</button></div></form>;
}

function PickupCompletion({ order, completePickup }) {
  const [open,setOpen]=useState(false),[saving,setSaving]=useState(false),[receivedBy,setReceivedBy]=useState(''),[documentHint,setDocumentHint]=useState('');
  if(order.status!=='READY'||order.delivery_method_snapshot?.type!=='PICKUP')return null;
  if(!open)return <div className="od-status-action"><div><strong>Pedido listo para retirar</strong><small>Entrégalo en mostrador a la persona autorizada. No requiere ruta ni repartidor.</small></div><button type="button" className="od-button primary" onClick={()=>setOpen(true)}>Entregar en mostrador</button></div>;
  const submit=async event=>{event.preventDefault();setSaving(true);const saved=await completePickup({received_by:receivedBy.trim(),document_hint:documentHint.trim()});setSaving(false);if(saved)setOpen(false);};
  return <form className="od-address-correction" onSubmit={submit}><p>Confirma a quién se entregó el pedido. Como evidencia opcional usa solo una referencia parcial; no guardes fotografías ni el documento completo.</p><label>Entregado a<input required minLength="2" maxLength="120" value={receivedBy} onChange={event=>setReceivedBy(event.target.value)}/></label><label>Referencia parcial (opcional)<input maxLength="40" value={documentHint} onChange={event=>setDocumentHint(event.target.value)} placeholder="Ej. últimos 4 dígitos"/></label><div className="od-address-actions"><button type="button" className="od-button secondary" onClick={()=>setOpen(false)}>Cancelar</button><button type="submit" className="od-button primary" disabled={saving}>{saving?'Confirmando…':'Confirmar entrega'}</button></div></form>;
}

function SideCard({ title, children }) {
  return <section className="od-card od-side-card"><div className="od-card-title"><h2>{title}</h2></div><div className="od-side-content">{children}</div></section>;
}

function CopyAddress({ address }) {
  const [copied, setCopied] = useState('');
  const copy = async () => {
    let done = false;
    try { await navigator.clipboard.writeText(address); done = true; }
    catch { const field = document.createElement('textarea'); field.value = address; field.setAttribute('readonly', ''); field.style.position = 'fixed'; field.style.opacity = '0'; document.body.append(field); field.select(); done = document.execCommand('copy'); field.remove(); }
    setCopied(done ? 'Dirección copiada' : 'No se pudo copiar. Selecciona la dirección y cópiala manualmente.');
    window.setTimeout(() => setCopied(''), 2500);
  };
  return <><button type="button" className="od-button secondary full" disabled={!address} onClick={copy}>{copied === 'Dirección copiada' ? <><FinanceIcon name="check"/>Dirección copiada</> : 'Copiar dirección'}</button><span className="od-copy-feedback" role="status">{copied === 'Dirección copiada' ? '' : copied}</span></>;
}

function FailedDeliveryReceipt({order, submit}) {
  const [draft,setDraft]=useState({}),[detail,setDetail]=useState(''),[pending,setPending]=useState(false);
  const [request,setRequest]=useState(null);
  const lines=order.failed_delivery_return||[];
  const names=new Map(order.items.map(item=>[item.product_id,item.product_name]));
  const conditions=[['sellable','Aptas para venta'],['damaged','Dañadas'],['lost','Faltantes confirmadas']];
  const items=lines.map(line=>({
    product_id:line.product_id,
    ...Object.fromEntries(conditions.map(([field])=>[field,Number(draft[line.product_id]?.[field]||0)])),
  })).filter(item=>item.sellable+item.damaged+item.lost>0);
  const exceedsPending=items.some(item=>item.sellable+item.damaged+item.lost>
    Number(lines.find(line=>line.product_id===item.product_id).pending)+1e-9);

  async function receive(event) {
    event.preventDefault();
    if(pending||exceedsPending||!items.length||detail.trim().length<3)return;
    const current=request||{key:crypto.randomUUID(),detail:detail.trim(),items};
    setRequest(current);setPending(true);
    try {
      if(await submit('CANCELLED',current)){setDraft({});setDetail('');setRequest(null);}
    } finally {setPending(false);}
  }
  return <form className="return-form" onSubmit={receive}>
    {lines.filter(line=>Number(line.pending)>0).map(line=><fieldset key={line.product_id} disabled={pending}>
      <legend>{names.get(line.product_id)||'Producto'} · Pendientes {line.pending}</legend>
      {conditions.map(([field,label])=><label key={field}>{label}
        <input type="number" min="0" max={line.pending} step="0.000001" value={draft[line.product_id]?.[field]??''}
          onChange={event=>{setRequest(null);setDraft(current=>({...current,[line.product_id]:{...current[line.product_id],[field]:event.target.value}}));}}/>
      </label>)}
    </fieldset>)}
    <label>Evidencia de recepción o merma
      <textarea value={detail} disabled={pending} minLength={3} maxLength={500} required
        onChange={event=>{setRequest(null);setDetail(event.target.value);}}/>
    </label>
    <button type="submit" className="od-button primary" disabled={pending||exceedsPending||!items.length}>
      {pending?'Registrando…':'Registrar retorno'}
    </button>
  </form>;
}

export default function OrderDetail({ runtime, order, companyProfile, writable, reviewPayment, transition, addNote, correctAddress, completePickup, canCorrectAddress, requestReturn, decideReturn, receiveReturn, permissions, nodes, close, nodeName, canOpenCustomer }) {
  const detailHref = useCommerceHref();
  const delivery = order.delivery_snapshot || {}, customer = order.customer_snapshot || {}, payment = order.payment_snapshot || {};
  const isPickup=order.delivery_method_snapshot?.type==='PICKUP',paymentReady=['VALIDATED','PAID','PENDING_COLLECTION'].includes(payment.status),refundRequired=order.status==='CANCELLED'&&!payment.refunded_at&&payment.status!=='REFUNDED'&&(['VALIDATED','PAID'].includes(payment.status)||Boolean(payment.paid_at)),next=(NEXT[order.status]||[]).filter(value=>value!=='CANCELLED'&&(!isPickup||value!=='OUT_FOR_DELIVERY')&&(value!=='CONFIRMED'||paymentReady)),handoff=handoffFor(order),address=delivery.address||delivery.address_line_1||'';
  const failedDelivery=order.status==='READY'&&(
    (order.history||[]).some(event=>event.reason==='DELIVERY_FAILED')
    ||(order.delivery_attempts||[]).some(attempt=>attempt.status==='FAILED'));
  const canReceiveFailedDelivery=writable&&!order.route_ref&&permissions.includes('catalog.inventory.returns.receive');
  const returnStarted=(order.failed_delivery_return||[]).some(line=>Number(line.sellable)+Number(line.damaged)+Number(line.lost)>0);
  const showHandoff=handoff&&!returnStarted;
  const handoffHref=handoff?.route==='routes'&&order.route_ref?detailHref('routes',order.route_ref):handoff?.detail?detailHref(handoff.route,order.id):handoff?detailHref(handoff.route):'';
  const units=order.items.reduce((sum,item)=>sum+Number(item.quantity||0),0),initials=(customer.name||'C').split(/\s+/).slice(0,2).map(value=>value[0]).join('').toUpperCase();
  const financeUrl=MODULES.find(module=>module.id==='finance')?.href,customerUrl=canOpenCustomer&&financeUrl&&order.customer_id?`${financeUrl}#/modulos/finanzas/administracion/clientes/${encodeURIComponent(order.customer_id)}`:'',paymentReviewUrl=financeUrl?`${financeUrl}#/modulos/finanzas/administracion/cobros/${encodeURIComponent(order.id)}`:'';
  return <div className="figma-order-detail">
    <button type="button" className="od-back" onClick={close}><FinanceIcon name="arrow"/>Volver a pedidos</button>
    <div className="od-header"><div><div className="od-breadcrumb">E-commerce <span>/</span> Pedidos <span>/</span> {order.number}</div><h1>Pedido {order.number}</h1><p>Creado el {dateTime(order.created_at)} · Última actualización {dateTime(order.updated_at)}</p></div><div className="od-header-actions"><EcommerceHelp runtime={runtime} tourKey="order-detail" steps={[
      {target:'.od-status-heading',title:'Estado y total',text:'Comprueba el estado actual y el importe antes de actuar.'},
      {target:'.od-status-action',title:'Siguiente acción',text:'Sigue la indicación de esta etapa. Según el pedido, puedes confirmar, preparar, despachar, confirmar retiro o esperar la revisión del pago.'},
      {target:'.od-products',title:'Productos e importes',text:'Verifica las cantidades, precios, entrega y total.'},
      {target:'.od-side',title:'Cliente, entrega y pago',text:canCorrectAddress?'Consulta la información guardada. Si aparece Corregir dirección, puedes actualizar la ubicación operativa del pedido.':'Consulta los datos guardados del cliente, la entrega y el pago.'},
      {target:'.od-history',title:'Historial',text:'Consulta los cambios de estado y quién realizó cada operación.'},
      {target:'.order-returns',title:'Devoluciones y reembolsos',text:permissions.some(p=>['operations.returns.write','operations.returns.authorize','catalog.inventory.returns.receive'].includes(p))?'Abre esta sección para consultar devoluciones y realizar las acciones disponibles: solicitar, decidir o registrar la recepción.':'Consulta el seguimiento de las devoluciones y los reembolsos.'},
      {target:'#order-note',title:'Nota interna',text:'Escribe una observación de operación y guárdala en el pedido.'},
      ...(writable?[{target:'.od-cancel',title:'Cancelar o registrar un retorno',text:'Revisa la etapa del pedido. En una entrega fallida, registra las cantidades y la evidencia antes de cerrar el retorno.'}]:[]),
      {target:'.od-header-actions > button:not(.guided-help-trigger)',title:'Imprime el pedido',text:'Usa Imprimir o abre la vista previa del documento disponible para este pedido.'},
    ]}/><button type="button" className="od-button secondary" onClick={()=>window.print()}>Imprimir</button><OrderInvoicePreview key={order.id} order={order} companyProfile={companyProfile}/></div></div>
    <div className="od-layout">
      <div className="od-main">
        <section className="od-card"><div className="od-status-heading"><div><span>ESTADO ACTUAL</span><StatusBadge status={order.status}>{statusLabel(order.status)}</StatusBadge></div><strong>{money(order.total,order.currency)}</strong></div>
          {order.status==='CANCELLED'?<p className="cancelled-note od-cancelled">Este pedido fue cancelado y su ciclo operativo terminó.{refundRequired?<><br/><strong>Pago registrado: reembolso pendiente de revisión en Finanzas.</strong></>:null}</p>:<Progress status={order.status}/>}
          {writable?<PickupCompletion order={order} completePickup={completePickup}/>:null}
          {next[0]&&writable?<div className="od-status-action"><div><strong>Siguiente etapa: {statusLabel(next[0])}</strong><small>La actualización quedará registrada en el historial del pedido.</small></div><button type="button" className="od-button primary" onClick={()=>transition(next[0])}>Marcar como {statusLabel(next[0])}</button></div>:order.status==='PENDING'&&payment.status==='PENDING_VERIFICATION'?<div className="od-status-action"><div><strong>{order.payment_review?.finance_required===false?'En espera de comprobar el ingreso':'En espera de validación de Finanzas'}</strong><small>{order.payment_review?.finance_required===false?'Una persona autorizada de la tienda debe comprobar el pago antes de confirmar el pedido.':'Operaciones continuará cuando Finanzas valide el pago.'}</small></div></div>:order.status==='PENDING'&&payment.status==='REJECTED'?<div className="od-status-action"><div><strong>Pago rechazado</strong><small>El pedido no puede confirmarse mientras el pago permanezca rechazado.</small></div></div>:showHandoff?<div className="od-status-action"><div><strong>{handoff.title}</strong><small>{handoff.note}</small></div>{handoff.route?<a className="od-button primary" href={handoffHref}>{handoff.label}</a>:null}</div>:null}
        </section>
        <section className="od-card od-products"><div className="od-card-title"><div><h2>Productos del pedido</h2><p>{units} {units===1?'unidad':'unidades'} en total</p></div></div>
          {order.items.map((item,index)=><div className="od-product-line" key={item.id||item.position||index}><span className="od-product-image"><FinanceIcon name="package"/></span><div><strong>{item.product_name||'Producto sin nombre'}</strong><small>SKU: {item.product_code||'Sin referencia'} · Cantidad: {item.quantity}</small></div><span>{money(item.unit_price,order.currency)}</span><strong>{money(item.subtotal,order.currency)}</strong></div>)}
          <div className="od-totals"><span>Subtotal <b>{money(order.subtotal,order.currency)}</b></span><span>Entrega <b>{money(order.delivery_fee,order.currency)}</b></span><span>Total <b>{money(order.total,order.currency)}</b></span></div>
        </section>
        <OrderHistory history={order.history} attempts={order.delivery_attempts} returns={order.returns||[]} payment={payment} refundRequired={refundRequired}/>
        <OrderReturns order={order} records={order.returns||[]} permissions={permissions} nodes={nodes} requestReturn={requestReturn} decideReturn={decideReturn} receiveReturn={receiveReturn}/>
        {returnStarted&&<section className="od-card"><h2>Mercancía de la entrega fallida</h2><ul>
          {order.failed_delivery_return.map(line=><li key={line.product_id}>
            {order.items.find(item=>item.product_id===line.product_id)?.product_name||'Producto'} ·
            Aptas {line.sellable}, dañadas {line.damaged}, pérdida confirmada {line.lost}, pendientes {line.pending}
          </li>)}
        </ul></section>}
        <DeliveryAttempts order={order} companyProfile={companyProfile} attempts={order.delivery_attempts}/>
        <OrderNotesPreview key={order.id} notes={order.notes||[]} writable={writable} addNote={addNote}/>
        {failedDelivery?<div className="od-cancel">
          <p>Registra lo que vuelve al nodo original. Las unidades sin recibir quedan pendientes hasta que se reciban o se declare su pérdida.</p>
          {returnStarted&&<p>Retorno en curso. El pedido no se puede enviar a otra ruta.</p>}
          {canReceiveFailedDelivery&&order.failed_delivery_return?.length>0&&<FailedDeliveryReceipt key={order.id+':'+order.version} order={order} submit={transition}/>}
        </div>:writable&&(NEXT[order.status]||[]).includes('CANCELLED')?<div className="od-cancel"><button type="button" className="od-button danger" onClick={()=>transition('CANCELLED')}>Cancelar pedido</button></div>:null}
      </div>
      <div className="od-side">
        <SideCard title="Cliente"><div className="od-customer"><span>{initials}</span><div><strong>{customer.name||'Cliente del pedido'}</strong><small>Datos guardados en este pedido</small></div></div><dl className="snapshot-fields"><div><dt>Correo</dt><dd>{customer.email||'Sin registrar en el pedido'}</dd></div><div><dt>Teléfono</dt><dd>{customer.phone||'Sin registrar en el pedido'}</dd></div></dl><SnapshotFields value={customer} exclude={['name','email','phone']}/>{customerUrl?<a className="od-button secondary full" href={customerUrl}>Ver ficha del cliente</a>:null}</SideCard>
        <SideCard title="Entrega"><dl className="snapshot-fields">{order.delivery_method_snapshot?.type==='PICKUP'?<div><dt>Punto de retiro</dt><dd>{order.delivery_method_snapshot.node_name||nodeName||'Nodo asignado'}</dd></div>:<div><dt>Dirección</dt><dd>{address||'Dirección por confirmar'}</dd></div>}<div><dt>Método</dt><dd>{order.delivery_method_snapshot?.name||(order.delivery_method==='scheduled'?'Entrega programada':'Entrega en tiempo real')}</dd></div>{nodeName?<div><dt>Nodo asignado</dt><dd>{nodeName}</dd></div>:null}</dl><DeliveryDetails delivery={delivery}/>{order.delivery_method_snapshot?.type==='PICKUP'?null:<><CopyAddress address={address}/>{canCorrectAddress?<AddressCorrection order={order} correctAddress={correctAddress}/>:null}</>}</SideCard>
        <SideCard title="Pago"><dl className="snapshot-fields"><div><dt>Método</dt><dd>{paymentMethodLabel(payment.method,payment)}</dd></div><div><dt>Estado</dt><dd>{paymentStatusLabel(payment.status,payment)}</dd></div>{refundRequired?<div><dt>Cancelación</dt><dd>Reembolso pendiente en Finanzas</dd></div>:null}</dl><PaymentDetails payment={payment}/>{order.status==='PENDING'&&payment.status==='PENDING_VERIFICATION'&&order.payment_review?.finance_required!==false&&permissions?.includes('administration.receipts.validate')&&paymentReviewUrl?<div className="od-status-action"><div><strong>Revisa el comprobante antes de confirmar</strong><small>Finanzas registra la decisión y, al validar, el pedido pasa a Confirmado.</small></div><a className="od-button primary full" href={paymentReviewUrl}>Validar pago en Finanzas</a></div>:null}{order.status==='PENDING'&&payment.status==='PENDING_VERIFICATION'&&order.payment_review?.can_review_in_ecommerce===true?<ManualPaymentReview onReview={reviewPayment}/>:null}</SideCard>
      </div>
    </div>
  </div>;
}
