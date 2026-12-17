import React, {useState} from 'react';

export default function BankTransferFields({recipient = {},onChange=()=>{}}) {
  const [international,setInternational]=useState(recipient.schemaVersion===2||!recipient.accountNumber);
  const [show,setShow]=useState(recipient.showOnConfirmation!==false);
  const details=recipient.accountDetails||[recipient.bankName,recipient.accountNumber,recipient.document].filter(Boolean).join('\n');
  return <>
    <input type="hidden" name="transferFormat" value={international?'international':'legacy'}/>
    {!international?<><p>Se conservan los datos bancarios existentes.</p><button type="button" className="ops-button secondary" onClick={()=>{setInternational(true);onChange();}}>Actualizar datos bancarios al formato internacional</button><div className="payment-fields">
      {['Document','BankCode','BankName','Account','Holder'].map((key,index)=><label key={key}>{['Documento','Código bancario','Banco','Número de cuenta','Titular'][index]}<input name={`transfer${key}`} defaultValue={recipient[{Document:'document',BankCode:'bankCode',BankName:'bankName',Account:'accountNumber',Holder:'accountHolder'}[key]]||''}/></label>)}
    </div></>:<div className="payment-fields">
      <label className="payment-field-wide">Titular de la cuenta<input name="transferHolder" defaultValue={recipient.accountHolder||''} minLength={2} maxLength={120}/></label>
      <label className="payment-field-wide">Datos de la cuenta<textarea name="transferDetails" defaultValue={details} rows={4} maxLength={1500} placeholder="Banco, IBAN, BIC/SWIFT, número de cuenta u otros datos necesarios según el país"/></label>
      <label className="payment-field-wide">Dirección de la sucursal bancaria<textarea name="transferBankAddress" defaultValue={recipient.bankAddress||''} rows={2} maxLength={500}/></label>
      <label className="payment-field-wide">Información al cliente<textarea name="transferInformation" defaultValue={recipient.customerInformation||''} rows={3} maxLength={1000} placeholder="Plazo de pago, comprobación del ingreso y condiciones para preparar el pedido"/></label>
      <label className="ops-switch-row payment-field-wide"><span><strong>Mostrar los datos en la confirmación del pedido</strong><small>El pedido queda pendiente hasta comprobar el ingreso.</small></span><span className="ops-switch"><input name="transferShowConfirmation" type="checkbox" role="switch" checked={show} onChange={event=>setShow(event.target.checked)}/><i aria-hidden="true"/></span></label>
    </div>}
  </>;
}
