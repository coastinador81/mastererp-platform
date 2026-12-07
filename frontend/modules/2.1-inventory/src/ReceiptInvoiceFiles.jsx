import React, { useCallback, useEffect, useState } from 'react';
import { closeReceiptWithInvoice, getReceiptInvoiceDownload, listReceiptInvoiceFiles, uploadReceiptInvoice } from './inventory-receipts-api.js';

function displayName(object) {
  return object?.length > 37 ? object.slice(37) : object;
}

export default function ReceiptInvoiceFiles({ session, orderId, invoiceNumber, countVersion, registeredInvoice, comparisonStatus, closed = false, onClosed }) {
  const [files, setFiles] = useState([]);
  const [file, setFile] = useState(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');
  const [inputKey, setInputKey] = useState(0);
  const [closing, setClosing] = useState(false);
  const [invoiceValidated, setInvoiceValidated] = useState(false);
  const invoiceNumberMatches = Boolean(registeredInvoice?.number && registeredInvoice.number === invoiceNumber);

  const refresh = useCallback(async signal => {
    setLoading(true);
    setError('');
    try {
      const rows = await listReceiptInvoiceFiles(session.tenantId, session.companyId, orderId, signal);
      if (!signal?.aborted) setFiles(rows);
    } catch (cause) {
      if (!signal?.aborted) setError(cause?.message || 'No se pudieron consultar los archivos de factura.');
    } finally {
      if (!signal?.aborted) setLoading(false);
    }
  }, [session.tenantId, session.companyId, orderId]);

  useEffect(() => {
    const controller = new AbortController();
    refresh(controller.signal);
    return () => controller.abort();
  }, [refresh]);

  async function upload(event) {
    event.preventDefault();
    if (!file || saving) return;
    const controller = new AbortController();
    setSaving(true);
    setError('');
    setMessage('');
    try {
      await uploadReceiptInvoice(session.tenantId, session.companyId, orderId, file, controller.signal);
      setFile(null);
      setInputKey(value => value + 1);
      setMessage('Factura guardada y vinculada a esta orden.');
      await refresh(controller.signal);
    } catch (cause) {
      setError(cause?.message || 'No se pudo subir la factura.');
    } finally {
      setSaving(false);
    }
  }

  async function download(item) {
    try {
      const url = await getReceiptInvoiceDownload(session.tenantId, session.companyId, orderId, item.object);
      const link = document.createElement('a');
      link.href = url;
      link.rel = 'noreferrer';
      document.body.append(link);
      link.click();
      link.remove();
    } catch (cause) {
      setError(cause?.message || 'No se pudo descargar la factura.');
    }
  }

  async function closeReceipt(result) {
    if (closing || closed) return;
    setClosing(true);
    setError('');
    setMessage('');
    try {
      const currentVersion = Number(countVersion);
      if (!Number.isSafeInteger(currentVersion) || currentVersion < 1) {
        throw new Error('No se encontró la versión del conteo. Actualiza la orden e inténtalo de nuevo.');
      }
      const receipt = await closeReceiptWithInvoice(session.tenantId, session.companyId, orderId, currentVersion, result, result === 'completada' && invoiceValidated);
      const costsUpdated = Number(receipt.cost_products_updated);
      const stockUpdated = Number(receipt.stock_products_updated);
      setMessage(result === 'completada'
        ? Number.isSafeInteger(costsUpdated) && Number.isSafeInteger(stockUpdated)
          ? `Recepción completada: stock sumado en ${stockUpdated} productos y costo actualizado en ${costsUpdated} productos del catálogo.`
          : 'Recepción completada, pero el servicio no devolvió los totales de stock y costo. Actualiza el inventario y el catálogo para confirmar.'
        : 'Recepción marcada como incompleta. No se actualizó stock ni costo; requiere seguimiento.');
      onClosed?.(receipt);
    } catch (cause) {
      setError(cause?.message || 'No se pudo cerrar la recepción.');
    } finally {
      setClosing(false);
    }
  }

  return <section className="inventory-receipt-invoices" aria-label="Factura digital de la recepción">
    <div className="inventory-products-heading"><div><p className="inventory-tactical-kicker">DOCUMENTO DEL PROVEEDOR</p><h3>Factura registrada en Finanzas</h3><p>Inventario consulta la misma factura vinculada a la orden; no genera una segunda factura.</p></div></div>
    {registeredInvoice && <div className="inventory-receipt-validation" aria-label="Factura registrada">
      <strong>Factura {registeredInvoice.number || 'sin número'}</strong>
      <p>Fecha {registeredInvoice.date || '—'} · {registeredInvoice.currency || '—'} {registeredInvoice.total ?? '—'} · Proveedor vinculado a la orden</p>
      {!invoiceNumberMatches && <p role="alert">El número de factura registrada no coincide con el capturado en Inventario ({invoiceNumber || 'sin número'}). Verifica la orden en Finanzas.</p>}
      <div className="inventory-table-scroll"><table><caption className="inventory-sr-only">Productos guardados en la factura de proveedor</caption><thead><tr><th scope="col">#</th><th scope="col">Producto facturado</th><th scope="col">Cantidad en factura</th></tr></thead><tbody>
        {(registeredInvoice.lines || []).map((line, index) => <tr key={`${registeredInvoice.id}-${index}`}><td>{index + 1}</td><th scope="row">{line.description || 'Sin descripción'}</th><td>{line.quantity}</td></tr>)}
        {!registeredInvoice.lines?.length && <tr><td colSpan={3}>La factura guardada no contiene líneas para comparar.</td></tr>}
      </tbody></table></div>
    </div>}
    {!registeredInvoice && comparisonStatus && <p className="inventory-date-error" role="alert">No hay una factura de proveedor guardada en Finanzas y vinculada a esta orden. Compras debe guardar la factura antes de completar la recepción.</p>}
    {loading && <p className="inventory-products-scope" role="status">Consultando facturas adjuntas…</p>}
    {error && <p className="inventory-date-error" role="alert">{error} <button type="button" onClick={() => refresh()}>Reintentar</button></p>}
    {!loading && files.length > 0 && <ul className="inventory-receipt-invoice-list">{files.map(item => <li key={item.object}>
      <span><strong>{displayName(item.object)}</strong><small>{Math.max(1, Math.ceil(item.size / 1024))} KB</small></span>
      <button type="button" className="inventory-receipt-refresh" onClick={() => download(item)}>Descargar</button>
    </li>)}</ul>}
    {!loading && !files.length && !error && <p className="inventory-products-scope">Aún no hay una factura adjunta a esta orden.</p>}
    {!closed && <form className="inventory-receipt-invoice-upload" onSubmit={upload}>
      <label><span>Adjuntar factura del proveedor</span><input key={inputKey} type="file" accept="application/pdf,image/png,image/jpeg" disabled={saving || closing} onChange={event => { setError(''); setFile(event.target.files?.[0] || null); }}/></label>
      <small>PDF, PNG o JPG · hasta 10 MB</small>
      <button type="submit" className="inventory-receipt-primary" disabled={!file || saving || closing}>{saving ? 'Subiendo…' : 'Adjuntar factura'}</button>
    </form>}
    {!closed && comparisonStatus === 'coincide' && <div className="inventory-receipt-close-actions">
      <label><input type="checkbox" checked={invoiceValidated} onChange={event => setInvoiceValidated(event.target.checked)} disabled={!invoiceNumberMatches || closing}/>
        Confirmo que verifiqué productos y cantidades recibidas contra la factura registrada.
      </label>
      <button type="button" className="inventory-receipt-primary" disabled={closing || saving || !invoiceNumberMatches || !invoiceValidated || !countVersion} onClick={() => closeReceipt('completada')}>{closing ? 'Cerrando…' : 'Completar recepción'}</button>
    </div>}
    {!closed && comparisonStatus === 'diferencias' && <div className="inventory-receipt-close-actions">
      <p>Si ya verificaste físicamente y la diferencia persiste al contrastarla con la factura, marca la recepción como incompleta.</p>
      <button type="button" className="inventory-receipt-incomplete" disabled={closing || saving} onClick={() => closeReceipt('incompleta')}>{closing ? 'Guardando…' : 'Marcar como incompleta'}</button>
    </div>}
    {message && <p className="inventory-receipt-status-message" role="status">{message}</p>}
  </section>;
}
