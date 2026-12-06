import React, { useCallback, useEffect, useState } from 'react';
import { closeReceiptWithInvoice, getReceiptInvoiceDownload, listReceiptInvoiceFiles, loadReceiptCount, uploadReceiptInvoice } from './inventory-receipts-api.js';

function displayName(object) {
  return object?.length > 37 ? object.slice(37) : object;
}

export default function ReceiptInvoiceFiles({ session, orderId, comparisonStatus, closed = false, onClosed }) {
  const [files, setFiles] = useState([]);
  const [file, setFile] = useState(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');
  const [inputKey, setInputKey] = useState(0);
  const [closing, setClosing] = useState(false);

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
    if (closing || closed || !files.length) return;
    setClosing(true);
    setError('');
    setMessage('');
    try {
      const latestCount = await loadReceiptCount(session.tenantId, session.companyId, orderId);
      const currentVersion = Number(latestCount?.version);
      if (!Number.isSafeInteger(currentVersion) || currentVersion < 1) {
        throw new Error('No se pudo validar la versión actual del conteo. Actualiza la orden e inténtalo de nuevo.');
      }
      const receipt = await closeReceiptWithInvoice(session.tenantId, session.companyId, orderId, files[0].object, currentVersion, result);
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
    <div className="inventory-products-heading"><div><p className="inventory-tactical-kicker">DOCUMENTO DEL PROVEEDOR</p><h3>Factura digital</h3><p>El archivo queda adjunto a la orden de compra; no crea ni contabiliza una factura financiera.</p></div></div>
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
    {!closed && files.length > 0 && comparisonStatus === 'coincide' && <div className="inventory-receipt-close-actions">
      <p>Conteo y orden coinciden, y la factura está adjunta. Puedes completar la recepción.</p>
      <button type="button" className="inventory-receipt-primary" disabled={closing || saving} onClick={() => closeReceipt('completada')}>{closing ? 'Cerrando…' : 'Completar recepción'}</button>
    </div>}
    {!closed && files.length > 0 && comparisonStatus === 'diferencias' && <div className="inventory-receipt-close-actions">
      <p>Si ya verificaste físicamente y la diferencia persiste al contrastarla con la factura, marca la recepción como incompleta.</p>
      <button type="button" className="inventory-receipt-incomplete" disabled={closing || saving} onClick={() => closeReceipt('incompleta')}>{closing ? 'Guardando…' : 'Marcar como incompleta'}</button>
    </div>}
    {message && <p className="inventory-receipt-status-message" role="status">{message}</p>}
  </section>;
}
