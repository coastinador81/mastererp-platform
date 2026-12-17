import React,{useState} from 'react';

export default function ManualPaymentReview({onReview}) {
  const [checked,setChecked]=useState(false),[reason,setReason]=useState(''),[busy,setBusy]=useState(false);
  async function submit(event){event.preventDefault();if(!checked||busy||reason.trim().length<3)return;setBusy(true);try{await onReview(reason.trim());}finally{setBusy(false);}}
  return <form className="od-status-action od-manual-review" onSubmit={submit}>
    <div><strong>Revisa el ingreso antes de confirmar</strong><small>Comprueba el abono en la cuenta del comercio. La referencia del comprador no acredita el cobro. La decisión y el responsable quedarán registrados.</small></div>
    <label>Detalle de la comprobación<textarea value={reason} onChange={event=>setReason(event.target.value)} minLength={3} maxLength={300} required disabled={busy} rows={3}/></label>
    <label className="od-review-check"><input type="checkbox" checked={checked} onChange={event=>setChecked(event.target.checked)} disabled={busy}/>He comprobado que el comercio recibió el importe del pedido.</label>
    <button type="submit" className="od-button primary full" disabled={busy||!checked||reason.trim().length<3}>{busy?'Registrando…':'Confirmar ingreso y pedido'}</button>
  </form>;
}
