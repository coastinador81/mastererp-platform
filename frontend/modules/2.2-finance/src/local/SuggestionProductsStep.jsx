import React from 'react';
import {displayCost,lineCost,suggestionTotals} from './suggestionCatalog.mjs';

export function SuggestionTotals({lines}){
 const totals=suggestionTotals(lines);
 return <div className="suggestion-totals" aria-live="polite"><span>{totals.missing?'Total parcial estimado':'Total estimado'}</span>{totals.groups.map(g=><strong key={g.currency}>{displayCost(g.total,g.currency)}</strong>)}{!totals.groups.length&&<p>Sin estimación disponible</p>}{totals.missing>0&&<p>{totals.missing} producto(s) pendiente(s) de cantidad, costo o moneda. No se consideran como cero.</p>}<small>Sin impuestos ni conversiones. Se calcula cada moneda por separado.</small></div>;
}
export default function SuggestionProductsStep({catalog,supplierId,onSupplier,quantities,onQuantity,onToggle,supplierLocked=false,lockedProducts=[]}){
 const selected=catalog.products.items.filter(p=>Object.hasOwn(quantities,p.id)).map(p=>({...p,quantity:quantities[p.id]}));
 return <div className="suggestion-products-step">
  <label>Proveedor<select value={catalog.suppliers.items.some(s=>s.id===supplierId)?supplierId:''} onChange={e=>onSupplier(e.target.value)} disabled={supplierLocked||catalog.suppliers.loading||Boolean(catalog.suppliers.error)} required><option value="">{catalog.suppliers.loading?'Cargando proveedores…':'Seleccionar proveedor…'}</option>{catalog.suppliers.items.map(s=><option key={s.id} value={s.id}>{s.name}{s.code?' · '+s.code:''}</option>)}</select></label>
  {!catalog.suppliers.loading&&!catalog.suppliers.error&&!catalog.suppliers.items.length&&<p role="status">No hay proveedores activos disponibles.</p>}
  {(catalog.suppliers.error||catalog.products.error)&&<div role="alert"><p>{catalog.suppliers.error||catalog.products.error}</p><button type="button" className="secondary" onClick={catalog.retry}>Reintentar catálogo</button></div>}
  {catalog.products.loading&&<p role="status">Consultando los productos asociados al proveedor…</p>}
  {supplierId&&!catalog.products.loading&&!catalog.products.error&&<>
   <p>Selecciona los productos e indica la cantidad requerida. El costo base se consulta de la ficha del producto y no se edita aquí.</p>
   <div className="table-scroll"><table><thead><tr>{['Seleccionar','Producto','Código','Cantidad requerida','Costo unitario','Moneda','Subtotal'].map(t=><th key={t} scope="col">{t}</th>)}</tr></thead><tbody>{catalog.products.items.map(product=>{
    const checked=Object.hasOwn(quantities,product.id),quantity=quantities[product.id]??'',total=lineCost(quantity,product.cost);
    return <tr key={product.id}><td><input type="checkbox" aria-label={'Seleccionar '+product.name} checked={checked} disabled={lockedProducts.includes(product.id)} onChange={e=>onToggle(product.id,e.target.checked)}/></td><td>{product.name}{product.unit&&<small className="demo-review-time">{product.unit}</small>}</td><td>{product.code||'Sin código'}</td><td><input type="number" aria-label={'Cantidad de '+product.name} disabled={!checked} min="0.000001" max="1000000" step="0.000001" value={quantity} onChange={e=>onQuantity(product.id,e.target.value)}/></td><td>{displayCost(product.cost,product.currency)}</td><td>{product.currency||'Sin definir'}</td><td>{checked&&total!==null?displayCost(total,product.currency):'Sin estimar'}</td></tr>;
   })}{!catalog.products.items.length&&<tr><td colSpan={7} className="empty">Este proveedor no tiene productos activos asociados.</td></tr>}</tbody></table></div>
  </>}
  <SuggestionTotals lines={selected}/>
 </div>;
}

export function SuggestionLines({lines,showProposals=false,onQuantity}){
 return <><div className="table-scroll"><table><thead><tr>{['Producto','Código',...(showProposals?['Sugerido por sistema (Inventario)','Propuesto por operador']:[]),'Cantidad a comprar','Costo unitario','Subtotal'].map(t=><th key={t} scope="col">{t}</th>)}</tr></thead><tbody>{lines.map(l=><tr key={l.id}><td>{l.name}</td><td>{l.code||'Sin código'}</td>{showProposals&&<><td>{l.systemQuantity??'Sin propuesta'}</td><td>{l.operatorQuantity??'Sin propuesta'}</td></>}<td>{onQuantity?<input type="number" aria-label={'Cantidad a comprar de '+l.name} min="0.000001" max="1000000" step="0.000001" value={l.quantity} onChange={e=>onQuantity(l.id,e.target.value)}/>:l.quantity}</td><td>{displayCost(l.cost,l.currency)}</td><td>{displayCost(lineCost(l.quantity,l.cost),l.currency)}</td></tr>)}</tbody></table></div><SuggestionTotals lines={lines}/></>;
}
