import React from 'react';

/** Edits the existing custom method contract; never configures a provider. */
export default function ManualPaymentEditor({item,onChange}) {
  const fields=item.fields||[];
  const updateField=(id,changes)=>onChange({fields:fields.map(field=>field.id===id?{...field,...changes}:field)});
  return <div className="payment-fields payment-custom-fields">
    <label>Nombre visible<input value={item.name} maxLength={60} placeholder="Ej. Pago Móvil, MB WAY manual o Bizum manual" onChange={event=>onChange({name:event.target.value})}/></label>
    <label>Formato de referencia<select value={item.referenceFormat||'numeric'} onChange={event=>onChange({referenceFormat:event.target.value})}><option value="numeric">Solo números</option><option value="text">Letras y números</option></select></label>
    <label className="payment-field-wide">Instrucciones y datos del destinatario<textarea value={item.instructions} maxLength={500} rows={3} placeholder="Titular, cuenta o teléfono del destinatario y pasos para pagar" onChange={event=>onChange({instructions:event.target.value})}/></label>
    <p className="payment-field-wide payment-fieldset-help">La referencia es obligatoria. El pago queda pendiente hasta que el comercio compruebe el ingreso. Estos métodos no tienen confirmación automática de un proveedor.</p>
    {fields.map(field=><fieldset key={field.id} className="payment-field-wide"><legend>Dato del comprador</legend><div className="payment-fields">
      <label>Etiqueta<input value={field.label} maxLength={60} required onChange={event=>updateField(field.id,{label:event.target.value})}/></label>
      <label>Tipo<select value={field.type} onChange={event=>updateField(field.id,{type:event.target.value})}><option value="text">Texto</option><option value="tel">Teléfono internacional</option></select></label>
      <label className="ops-switch-row"><input type="checkbox" checked={field.required} onChange={event=>updateField(field.id,{required:event.target.checked})}/>Obligatorio</label>
      <button type="button" className="ops-button secondary" onClick={()=>onChange({fields:fields.filter(row=>row.id!==field.id)})}>Quitar campo</button>
    </div></fieldset>)}
    {fields.length<5&&<button type="button" className="ops-button secondary" onClick={()=>onChange({fields:[...fields,{id:`field_${Date.now().toString(36)}`,label:'',type:'text',required:false}]})}>Agregar dato del comprador</button>}
  </div>;
}
