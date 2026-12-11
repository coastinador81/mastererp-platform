import React from 'react';

export default function CatalogProductInformation({value = {}, onChange, disabled}) {
  const update = (key, text) => {
    const next = {...value};
    if (text.trim()) next[key] = text;
    else delete next[key];
    onChange(next);
  };
  return <section className="cat-form-section"><h2>Información pública del producto</h2>
    <p>Opcional. Solo se muestra cuando tiene contenido. La caducidad disponible pertenece al lote de Inventario.</p>
    <div className="cat-fields">
      <label>ITF de caja<input inputMode="numeric" pattern="[0-9]{14}" maxLength={14} value={value.itf || ''} disabled={disabled} onChange={event => update('itf', event.target.value)} placeholder="14 dígitos"/></label>
      <label>Ficha técnica (URL HTTPS)<input type="url" pattern="https://.*" maxLength={2048} value={value.technical_sheet_url || ''} disabled={disabled} onChange={event => update('technical_sheet_url', event.target.value)}/></label>
      {Object.entries({details:'Detalles adicionales', logistics:'Información logística', ingredients:'Ingredientes', allergens:'Alérgenos', nutrition:'Información nutricional (incluye unidades y referencia por 100 g / 100 ml o porción)'}).map(([key,label]) =>
        <label className="cat-full" key={key}>{label}<textarea maxLength={4000} value={value[key] || ''} disabled={disabled} onChange={event => update(key,event.target.value)}/></label>)}
    </div></section>;
}
