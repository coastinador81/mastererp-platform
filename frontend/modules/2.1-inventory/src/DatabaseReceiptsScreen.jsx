import React, { useEffect, useMemo, useState } from 'react';
import { loadInventoryNodes, loadPurchaseOrder, loadPurchaseOrders, loadReceiptCount, saveReceiptCount, saveReceiptStatus, sessionErrorMessage, startReceiptCount } from './inventory-receipts-api.js';
import ReceiptInvoiceFiles from './ReceiptInvoiceFiles.jsx';

function formatDate(value) {
  if (!value) return '—';
  const date = new Date(`${value}T00:00:00`);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleDateString('es-VE');
}

function orderReference(order) {
  return order.number || `OC-${String(order.id || '').slice(0, 8).toUpperCase()}`;
}

function formatAmount(value, currency) {
  if (value === null || value === undefined || value === '') return '—';
  return `${new Intl.NumberFormat('es-VE', { maximumFractionDigits: 2 }).format(Number(value))} ${currency || ''}`.trim();
}

function nodeLabel(node) {
  return node?.name || node?.nombre || node?.code || node?.id;
}

function orderNodeLabel(order, nodes) {
  return order.node || nodeLabel(nodes.find(node => node.id === order.node_id)) || '—';
}

function normalizeNodeName(value) {
  return String(value || '').trim().toLocaleLowerCase('es');
}

function receiptStatusErrorMessage(error) {
  if (error?.status === 409 && error?.code === 'stale_version') return 'Otra persona actualizó esta recepción. Vuelve a abrir la orden para ver el estado actual.';
  if (error?.status === 409 && error?.code === 'invalid_state') return 'La orden no admite este cambio de estado.';
  if (error?.status === 403) return 'Tu usuario no tiene permiso para cambiar el estado de la orden (Compras o Inventario).';
  return error?.message || 'No se pudo guardar el estado de recepción.';
}

// Estado unificado con Finanzas (migración 135): mismos valores y etiquetas que Compras.
function orderStatusKey(value) {
  const status = String(value || '').trim().toLocaleLowerCase('es').normalize('NFD').replace(/[\u0300-\u036f]/g, '');
  if (['borrador', 'draft'].includes(status)) return 'borrador';
  if (['enviada', 'enviado', 'sent', 'issued'].includes(status)) return 'enviada';
  if (['aprobada', 'aprobado', 'approved'].includes(status)) return 'aprobada';
  if (['recibida', 'recibido', 'received'].includes(status)) return 'recibida';
  if (['transito', 'en transito', 'in transit', 'in_transit', 'en_transito'].includes(status)) return 'transito';
  if (status.startsWith('recepcion') || status.startsWith('en recepcion') || status.startsWith('receiving') || status === 'partial_receipt') return 'recepcion';
  if (['completado', 'completada', 'completed'].includes(status)) return 'completada';
  return '';
}

// Mismo orden y etiquetas que ORDER_STATES de Finanzas (purchaseOrders.mjs).
const ORDER_STATUSES = [
  ['borrador', 'Borrador'],
  ['enviada', 'Enviada'],
  ['recibida', 'Recibida'],
  ['aprobada', 'Aprobada'],
  ['transito', 'Tránsito'],
  ['recepcion', 'Recepción'],
  ['completada', 'Completada'],
];
// La lista de recepciones muestra las órdenes ya emitidas (todas salvo Borrador), incluidas las completadas.
const RECEIPT_STATUSES = ORDER_STATUSES.filter(([value]) => value !== 'borrador');

function AccessPanel({ session, onLogin, onLogout, onTenantChange, onCompanyChange, onRetry }) {
  if (session.status === 'loading') {
    return <div className="inventory-receipt-access" role="status">Comprobando la sesión de Inventario…</div>;
  }
  if (session.status === 'signed-out') {
    return <div className="inventory-receipt-access">
      <p>Inicia sesión con tu cuenta MasterERP para consultar las órdenes de esta empresa.</p>
      <button type="button" className="inventory-receipt-primary" onClick={onLogin}>Iniciar sesión</button>
    </div>;
  }
  if (session.status === 'error') {
    return <div className="inventory-receipt-access" role="alert">
      <p>{session.error}</p>
      <button type="button" onClick={onRetry}>Reintentar</button>
    </div>;
  }
  if (!session.spaces.length) {
    return <div className="inventory-receipt-access" role="status">
      <p>Tu cuenta no tiene espacios de MasterERP asignados.</p>
      <button type="button" onClick={onLogout}>Cerrar sesión</button>
    </div>;
  }
  const companies = session.context?.companies || [];
  return <div className="inventory-receipt-access">
    {session.spaces.length > 1
      ? <label><span>Espacio</span><select value={session.tenantId} onChange={event => onTenantChange(event.target.value)}>
        <option value="">Selecciona un espacio</option>
        {session.spaces.map(space => <option key={space.id} value={space.id}>{space.name}</option>)}
      </select></label>
      : <span className="inventory-receipt-context">{session.spaces[0].name}</span>}
    {session.tenantId && companies.length > 1
      ? <label><span>Empresa</span><select value={session.companyId} onChange={event => onCompanyChange(event.target.value)}>
        <option value="">Selecciona una empresa</option>
        {companies.map(company => <option key={company.id} value={company.id}>{company.name}</option>)}
      </select></label>
      : session.companyId && companies.length === 1
        ? <span className="inventory-receipt-context">{companies[0].name}</span>
        : null}
    {session.tenantId && !companies.length && <span className="inventory-receipt-context">No hay empresas autorizadas para consultar Compras.</span>}
    <button type="button" className="inventory-receipt-logout" onClick={onLogout}>Cerrar sesión</button>
  </div>;
}

export default function DatabaseReceiptsScreen({
  view,
  session,
  onLogin,
  onLogout,
  onTenantChange,
  onCompanyChange,
  onRetrySession,
  onAuthExpired,
}) {
  const [search, setSearch] = useState('');
  const [selectedStatus, setSelectedStatus] = useState('');
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [nodes, setNodes] = useState([]);
  const [nodesLoading, setNodesLoading] = useState(false);
  const [nodesError, setNodesError] = useState('');
  const [selectedNodeId, setSelectedNodeId] = useState('');
  const [orders, setOrders] = useState([]);
  const [loading, setLoading] = useState(false);
  const [loadError, setLoadError] = useState('');
  const [selectedId, setSelectedId] = useState('');
  const [selectedOrder, setSelectedOrder] = useState(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [receiptStatusDraft, setReceiptStatusDraft] = useState('');
  const [statusSaving, setStatusSaving] = useState(false);
  const [statusMessage, setStatusMessage] = useState('');
  const [statusError, setStatusError] = useState('');
  const [countSession, setCountSession] = useState(null);
  const [countInvoiceNumber, setCountInvoiceNumber] = useState('');
  const [countDraft, setCountDraft] = useState({});
  const [countLoading, setCountLoading] = useState(false);
  const [countSaving, setCountSaving] = useState(false);
  const [countError, setCountError] = useState('');
  const [countMessage, setCountMessage] = useState('');
  const [refreshKey, setRefreshKey] = useState(0);
  const isPending = view === 'recepciones-pendientes';
  const isEntries = view === 'entradas';
  const isReceived = isEntries || view === 'recepciones-recibidas';

  useEffect(() => {
    if ((!isPending && !isReceived) || session.status !== 'signed-in' || !session.tenantId || !session.companyId) {
      setOrders([]);
      setLoadError('');
      setLoading(false);
      return undefined;
    }
    const controller = new AbortController();
    setLoading(true);
    setOrders([]);
    setLoadError('');
    setSelectedId('');
    setSelectedOrder(null);
    loadPurchaseOrders(session.tenantId, session.companyId, controller.signal)
      .then(items => { if (!controller.signal.aborted) setOrders(items); })
      .catch(error => { if (!controller.signal.aborted) { if (error?.status === 401) onAuthExpired(); else setLoadError(sessionErrorMessage(error)); } })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [isPending, isReceived, session.status, session.tenantId, session.companyId, refreshKey]);

  useEffect(() => {
    if ((!isPending && !isReceived) || session.status !== 'signed-in' || !session.tenantId || !session.companyId) {
      setNodes([]);
      setSelectedNodeId('');
      setNodesError('');
      setNodesLoading(false);
      return undefined;
    }
    const controller = new AbortController();
    setNodes([]);
    setSelectedNodeId('');
    setNodesLoading(true);
    setNodesError('');
    loadInventoryNodes(session.tenantId, session.companyId, controller.signal)
      .then(items => { if (!controller.signal.aborted) setNodes(items); })
      .catch(error => {
        if (controller.signal.aborted) return;
        if (error?.status === 401) onAuthExpired();
        else setNodesError(error?.status === 403 ? 'No tienes permiso para consultar los nodos de esta empresa.' : sessionErrorMessage(error));
      })
      .finally(() => { if (!controller.signal.aborted) setNodesLoading(false); });
    return () => controller.abort();
  }, [isPending, isReceived, session.status, session.tenantId, session.companyId, refreshKey]);

  useEffect(() => {
    if (!selectedId || !session.tenantId || !session.companyId) {
      setSelectedOrder(null);
      return undefined;
    }
    const controller = new AbortController();
    setDetailLoading(true);
    setReceiptStatusDraft('');
    setStatusMessage('');
    setStatusError('');
    setCountSession(null);
    setCountInvoiceNumber('');
    setCountDraft({});
    setCountError('');
    setCountMessage('');
    setLoadError('');
    setSelectedOrder(null);
    loadPurchaseOrder(session.tenantId, session.companyId, selectedId, controller.signal)
      .then(order => {
        if (controller.signal.aborted) return;
        const summary = orders.find(item => item.id === order.id);
        const combinedOrder = {
          ...summary,
          ...order,
          node_id: order.node_id ?? summary?.node_id,
          node: order.node ?? summary?.node,
          origin: order.origin ?? summary?.origin,
          currency: order.currency ?? summary?.currency,
          total: order.total !== undefined ? order.total : summary?.total,
        };
        setSelectedOrder(combinedOrder);
        setReceiptStatusDraft(orderStatusKey(combinedOrder.status));
      })
      .catch(error => { if (!controller.signal.aborted) { if (error?.status === 401) onAuthExpired(); else setLoadError(sessionErrorMessage(error)); } })
      .finally(() => { if (!controller.signal.aborted) setDetailLoading(false); });
    return () => controller.abort();
  }, [selectedId, session.tenantId, session.companyId, orders]);

  useEffect(() => {
    const status = orderStatusKey(selectedOrder?.status);
    if (!selectedOrder || !['transito', 'recepcion', 'completada'].includes(status) || !session.tenantId || !session.companyId) {
      setCountSession(null);
      setCountDraft({});
      setCountLoading(false);
      setCountError('');
      setCountMessage('');
      return undefined;
    }
    const controller = new AbortController();
    setCountLoading(true);
    setCountError('');
    loadReceiptCount(session.tenantId, session.companyId, selectedOrder.id, controller.signal)
      .then(item => { if (!controller.signal.aborted) setCountSession(item); })
      .catch(error => {
        if (controller.signal.aborted) return;
        if (error?.status === 401) onAuthExpired();
        else if (error?.status === 404) { setCountSession(null); setCountDraft({}); }
        else setCountError(error?.message || 'No se pudo consultar el conteo de recepción.');
      })
      .finally(() => { if (!controller.signal.aborted) setCountLoading(false); });
    return () => controller.abort();
  }, [selectedOrder?.id, selectedOrder?.status, session.tenantId, session.companyId, onAuthExpired]);

  useEffect(() => {
    if (!countSession) return;
    setCountInvoiceNumber(countSession.invoice_number || '');
    setCountDraft(Object.fromEntries((countSession.lines || []).map(line => [line.line_id, line.counted_quantity == null ? '' : String(line.counted_quantity)])));
  }, [countSession?.id, countSession?.version]);

  const invalidDateRange = Boolean(dateFrom && dateTo && dateFrom > dateTo);
  const selectedNode = nodes.find(node => node.id === selectedNodeId);
  const nodeAssociationMissing = Boolean(selectedNodeId && orders.length && !orders.some(order => order.node_id || (!isEntries && order.node)));
  const rows = useMemo(() => orders.filter(order => {
    const status = orderStatusKey(order.status);
    if (!status || status === 'borrador' || (isPending && status === 'completada') || (isReceived && status !== 'completada') || (selectedStatus && status !== selectedStatus)) return false;
    if (isEntries && selectedNodeId && order.node_id !== selectedNodeId) return false;
    if (!isEntries && selectedNodeId && order.node_id !== selectedNodeId && normalizeNodeName(order.node) !== normalizeNodeName(nodeLabel(selectedNode || {}))) return false;
    const haystack = `${orderReference(order)} ${order.supplier || ''} ${order.status || ''} ${orderNodeLabel(order, nodes)} ${order.origin || ''} ${order.currency || ''}`.toLocaleLowerCase('es');
    return (!search || haystack.includes(search.trim().toLocaleLowerCase('es')))
      && (!dateFrom || order.date >= dateFrom)
      && (!dateTo || order.date <= dateTo);
  }), [orders, nodes, search, dateFrom, dateTo, selectedNodeId, selectedNode, selectedStatus, isPending, isReceived, isEntries]);
  const title = isEntries ? 'Entradas' : isPending ? 'Órdenes pendientes de recepción' : 'Recepciones recibidas';
  const tableColumnCount = isPending ? 8 : 9;
  const currentReceiptStatus = orderStatusKey(selectedOrder?.status);
  // Completada solo se obtiene al cerrar el conteo y adjuntar la factura; cambiar el estado no contabiliza la recepción.
  const editableWorkflowStatuses = ORDER_STATUSES.filter(([value]) => value !== 'completada' || currentReceiptStatus === 'completada');
  const canSaveReceiptStatus = Boolean(selectedOrder && receiptStatusDraft && receiptStatusDraft !== currentReceiptStatus && !statusSaving);

  async function saveCurrentReceiptStatus() {
    if (!canSaveReceiptStatus) return;
    setStatusSaving(true);
    setStatusMessage('');
    setStatusError('');
    try {
      const updated = await saveReceiptStatus(session.tenantId, session.companyId, selectedOrder.id, receiptStatusDraft, selectedOrder.receipt_version ?? 0);
      const status = updated.status || receiptStatusDraft;
      setSelectedOrder(current => current ? { ...current, ...updated, status, receipt_version: updated.receipt_version ?? current.receipt_version ?? 0 } : current);
      setOrders(current => current.map(order => order.id === selectedOrder.id ? { ...order, status, receipt_version: updated.receipt_version ?? order.receipt_version ?? 0 } : order));
      setReceiptStatusDraft(orderStatusKey(status));
      setStatusMessage('Estado de recepción actualizado.');
      if (isPending && orderStatusKey(status) === 'completada') setSelectedId('');
    } catch (error) {
      if (error?.status === 401) onAuthExpired();
      else setStatusError(receiptStatusErrorMessage(error));
    } finally {
      setStatusSaving(false);
    }
  }

  async function beginBlindCount() {
    if (!selectedOrder || !countInvoiceNumber.trim() || countSaving) return;
    setCountSaving(true);
    setCountError('');
    setCountMessage('');
    try {
      const item = await startReceiptCount(session.tenantId, session.companyId, selectedOrder.id, countInvoiceNumber.trim());
      setCountSession(item);
      setSelectedOrder(current => current ? { ...current, status: 'recepcion' } : current);
      setOrders(current => current.map(order => order.id === selectedOrder.id ? { ...order, status: 'recepcion' } : order));
      setCountMessage('Conteo ciego iniciado. Registra las cantidades recibidas por producto.');
    } catch (error) {
      if (error?.status === 401) onAuthExpired();
      else if (error?.status === 409 && error?.code === 'invalid_state') setCountError('La orden debe estar en tránsito y sus productos vinculados al Catálogo para iniciar el conteo.');
      else setCountError(error?.status === 403 ? 'Tu usuario no tiene permiso para iniciar recepciones en este nodo.' : error?.message || 'No se pudo iniciar el conteo ciego.');
    } finally {
      setCountSaving(false);
    }
  }

  async function persistBlindCount() {
    if (!selectedOrder || !countSession || countSaving) return;
    const lines = countSession.lines || [];
    const complete = lines.length > 0 && lines.every(line => /^(?:0|[1-9]\d{0,11})(?:\.\d{1,6})?$/.test(String(countDraft[line.line_id] ?? '').trim()));
    if (!complete) {
      setCountError('Completa la cantidad recibida de cada producto antes de guardar.');
      return;
    }
    setCountSaving(true);
    setCountError('');
    setCountMessage('');
    try {
      const saved = await saveReceiptCount(session.tenantId, session.companyId, selectedOrder.id, countSession.version, lines.map(line => ({ line_id: line.line_id, quantity: String(countDraft[line.line_id]).trim() })));
      setCountSession(saved);
      setCountMessage(saved.comparison_status === 'coincide'
        ? 'Las cantidades recibidas coinciden con la orden.'
        : 'Hay diferencias. Verifica físicamente los productos y corrige el conteo si encuentras un error.');
    } catch (error) {
      if (error?.status === 401) onAuthExpired();
      else if (error?.status === 409 && error?.code === 'stale_version') setCountError('Otra persona guardó este conteo. Actualiza la orden antes de continuar.');
      else setCountError(error?.status === 403 ? 'Tu usuario no tiene permiso para guardar conteos en este nodo.' : error?.message || 'No se pudo guardar el conteo.');
    } finally {
      setCountSaving(false);
    }
  }

  if ((isPending || isReceived) && selectedId) {
    const statusLabel = ORDER_STATUSES.find(([value]) => value === orderStatusKey(selectedOrder?.status))?.[1] || selectedOrder?.status || 'Sin estado';
    const blindCount = ['transito', 'recepcion'].includes(orderStatusKey(selectedOrder?.status))
      || (orderStatusKey(selectedOrder?.status) === 'completada' && Boolean(countSession));
    return <section className="inventory-panel inventory-products inventory-receipt-page">
      <div className="inventory-products-heading inventory-receipt-page-heading">
        <div><p className="inventory-tactical-kicker">INVENTARIO · RECEPCIONES · DETALLE</p><h2>{selectedOrder ? orderReference(selectedOrder) : 'Información de la orden'}</h2><p>Información de la orden de compra y sus productos.</p></div>
        <button type="button" className="inventory-receipt-refresh" onClick={() => { setSelectedId(''); setSelectedOrder(null); }}>Volver a órdenes</button>
      </div>
      <AccessPanel session={session} onLogin={onLogin} onLogout={onLogout} onTenantChange={onTenantChange} onCompanyChange={onCompanyChange} onRetry={onRetrySession}/>
      {detailLoading && <div className="inventory-products-empty" role="status"><h3>Cargando información</h3><p>Consultando la orden y sus líneas…</p></div>}
      {!detailLoading && loadError && <p className="inventory-date-error" role="alert">{loadError}</p>}
      {!detailLoading && selectedOrder && <>
        <div className="inventory-receipt-overview">
          <article><span>Proveedor</span><strong>{selectedOrder.supplier || 'Sin proveedor'}</strong></article>
          <article><span>Fecha de la orden</span><strong>{formatDate(selectedOrder.date)}</strong></article>
          <article><span>Estado</span><strong>{statusLabel}</strong></article>
          <article><span>Nodo</span><strong>{orderNodeLabel(selectedOrder, nodes)}</strong></article>
          <article><span>Origen</span><strong>{selectedOrder.origin || '—'}</strong></article>
          {!blindCount && <article><span>Importe total</span><strong>{formatAmount(selectedOrder.total, selectedOrder.currency)}</strong></article>}
        </div>
        {blindCount ? <section className="inventory-receipt-lines" aria-label="Conteo ciego de recepción">
          <div className="inventory-products-heading"><div><p className="inventory-tactical-kicker">CONTEO CIEGO</p><h3>Productos recibidos</h3><p>El conteo no muestra cantidad ordenada ni costo.</p></div><span className="inventory-products-scope">{countSession?.lines?.length || selectedOrder.lines?.length || 0} líneas</span></div>
          {countLoading && <p className="inventory-products-scope" role="status">Consultando el conteo guardado…</p>}
          {!countLoading && !countSession && <div className="inventory-receipt-status-editor" aria-label="Iniciar conteo ciego">
            <div><h3>Factura del proveedor</h3><p>Ingresa el número de factura entregado en el nodo para iniciar el conteo.</p></div>
            <div className="inventory-receipt-status-actions"><label><span>Número de factura</span><input value={countInvoiceNumber} maxLength={120} onChange={event => setCountInvoiceNumber(event.target.value)} placeholder="Ej. PRUEBA-POLAR-20261130-001" disabled={countSaving}/></label><button type="button" className="inventory-receipt-primary" onClick={beginBlindCount} disabled={!countInvoiceNumber.trim() || countSaving}>{countSaving ? 'Iniciando…' : 'Iniciar conteo ciego'}</button></div>
          </div>}
          {!countLoading && countSession && <>
            <div className="inventory-receipt-count-banner"><span>Factura</span><strong>{countSession.invoice_number}</strong><span>{countSession.status === 'completada' ? 'Recepción completada' : countSession.status === 'incompleta' ? 'Recepción incompleta' : countSession.status === 'conteo_registrado' ? 'Conteo comparado' : 'Conteo en curso'}</span></div>
            {countSession.comparison_status && <div className="inventory-receipt-validation" role="status">
              <strong>{countSession.status === 'incompleta' ? 'Recepción incompleta' : countSession.comparison_status === 'coincide' ? 'Conteo coincidente' : 'Diferencias por verificar'}</strong>
              <p>{countSession.comparison_status === 'coincide'
                ? `Coinciden las ${countSession.matching_lines || 0} líneas contadas con la orden.`
                : `${countSession.different_lines || 0} líneas tienen diferencias. Verifica el conteo físico; si corriges cantidades, guarda de nuevo.`}</p>
            </div>}
            <div className="inventory-table-scroll"><table><caption className="inventory-sr-only">Conteo ciego de productos recibidos</caption><thead><tr><th scope="col">#</th><th scope="col">Producto</th><th scope="col">SKU</th>{countSession.comparison_status && <th scope="col">Cantidad ordenada</th>}<th scope="col">Cantidad recibida</th>{countSession.comparison_status && <th scope="col">Diferencia</th>}</tr></thead><tbody>{(countSession.lines || []).map((line, index) => <tr key={line.line_id}><td className="inventory-product-row-number">{index + 1}</td><th scope="row">{line.description || line.product_id || 'Producto sin descripción'}</th><td><code className="inventory-sku-code">{line.sku || '—'}</code></td>{countSession.comparison_status && <td>{line.ordered_quantity}</td>}<td><input aria-label={`Cantidad recibida de ${line.description || line.sku || `producto ${index + 1}`}`} className="inventory-receipt-count-input" type="number" min="0" step="any" inputMode="decimal" value={countDraft[line.line_id] ?? ''} onChange={event => setCountDraft(current => ({ ...current, [line.line_id]: event.target.value }))} disabled={countSaving || ['incompleta','completada'].includes(countSession.status)}/></td>{countSession.comparison_status && <td><span className={'inventory-product-status '+(line.matches ? 'inventory-product-status-good' : 'inventory-product-status-warning')}>{line.difference > 0 ? '+' : ''}{line.difference}</span></td>}</tr>)}{!countSession.lines?.length && <tr><td colSpan={countSession.comparison_status ? 6 : 4}>La orden no tiene líneas de productos vinculadas al catálogo.</td></tr>}</tbody></table></div>
            {countSession.status === 'incompleta' && <p className="inventory-date-error" role="status">Recepción incompleta. El conteo quedó cerrado; las existencias no se modificaron.</p>}
            <div className="inventory-receipt-count-actions"><p>{countSession.status === 'incompleta' ? 'Solicita seguimiento para reabrir el conteo.' : countSession.comparison_status ? 'El conteo puede corregirse después de verificar físicamente las cantidades.' : 'La cantidad esperada y la diferencia aparecerán después de guardar el conteo ciego.'}</p>{!['incompleta','completada'].includes(countSession.status) && <button type="button" className="inventory-receipt-primary" onClick={persistBlindCount} disabled={countSaving || !countSession.lines?.length}>{countSaving ? 'Guardando…' : countSession.comparison_status ? 'Guardar y comparar corrección' : 'Guardar y comparar'}</button>}</div>
            {countSession.comparison_status && <ReceiptInvoiceFiles session={session} orderId={selectedOrder.id} invoiceNumber={countSession.invoice_number} countVersion={countSession.version} registeredInvoice={countSession.supplier_invoice} comparisonStatus={countSession.comparison_status} closed={['incompleta','completada'].includes(countSession.status)} onClosed={receipt => { setCountSession(receipt); if (receipt.status === 'completada') { setSelectedOrder(current => current ? { ...current, status: 'completada' } : current); setOrders(current => current.map(order => order.id === selectedOrder.id ? { ...order, status: 'completada' } : order)); } }}/>}
          </>}
          {countMessage && <p className="inventory-receipt-status-message" role="status">{countMessage}</p>}
          {countError && <p className="inventory-date-error" role="alert">{countError}</p>}
        </section> : <section className="inventory-receipt-lines" aria-label="Productos de la orden">
          <div className="inventory-products-heading"><div><p className="inventory-tactical-kicker">CONTENIDO</p><h3>Productos y cantidades</h3></div><span className="inventory-products-scope">{selectedOrder.lines?.length || 0} líneas</span></div>
          <div className="inventory-table-scroll"><table><caption className="inventory-sr-only">Productos y cantidades de la orden de compra</caption><thead><tr><th scope="col">#</th><th scope="col">Producto o descripción</th><th scope="col">Cantidad ordenada</th></tr></thead><tbody>{(selectedOrder.lines || []).map((line, index) => <tr key={`${selectedOrder.id}-${line.line_id || index}`}><td className="inventory-product-row-number">{index + 1}</td><th scope="row">{line.description || line.product_id || 'Producto sin descripción'}</th><td>{line.quantity_ordered ?? '—'}</td></tr>)}{!selectedOrder.lines?.length && <tr><td colSpan="3">La orden no contiene líneas visibles.</td></tr>}</tbody></table></div>
        </section>}
        {!blindCount && <section className="inventory-receipt-status-editor" aria-label="Actualizar estado de recepción">
          <div><p className="inventory-tactical-kicker">SEGUIMIENTO DE ALMACÉN</p><h3>Estado de recepción</h3><p>Actualiza el avance de esta orden. Este control no completa la recepción ni registra stock o costo; usa el conteo ciego y el botón «Completar recepción» para contabilizarla.</p></div>
          <div className="inventory-receipt-status-actions">
            <label><span>Nuevo estado</span><select value={receiptStatusDraft || currentReceiptStatus} onChange={event => { setReceiptStatusDraft(event.target.value); setStatusMessage(''); setStatusError(''); }} disabled={statusSaving || detailLoading || currentReceiptStatus === 'completada'}>
              {editableWorkflowStatuses.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
            </select></label>
            <button type="button" className="inventory-receipt-primary" onClick={saveCurrentReceiptStatus} disabled={!canSaveReceiptStatus || receiptStatusDraft === 'completada'}>{statusSaving ? 'Guardando…' : 'Guardar estado'}</button>
          </div>
          {currentReceiptStatus === 'completada' && <p className="inventory-date-error" role="alert">Esta orden figura como completada sin un conteo de recepción asociado. El cambio manual de estado no registra stock ni costo; revisa el conteo antes de corregir existencias.</p>}
          {statusMessage && <p className="inventory-receipt-status-message" role="status">{statusMessage}</p>}
          {statusError && <p className="inventory-date-error" role="alert">{statusError}</p>}
        </section>}
        {!blindCount && selectedOrder.receipt_validation?.reasons?.length > 0 && <div className="inventory-receipt-validation"><strong>Validación de recepción pendiente</strong><ul>{selectedOrder.receipt_validation.reasons.map(reason => <li key={reason.code}>{reason.message}</li>)}</ul></div>}
      </>}
    </section>;
  }

  return <section className="inventory-panel inventory-products">
    <div className="inventory-products-heading"><div>
      <p className="inventory-tactical-kicker">INVENTARIO · RECEPCIONES</p>
      <h2>{title}</h2>
      <p>{isPending ? 'Órdenes de compra pendientes de completar la recepción.' : 'Órdenes completadas en almacén, leídas desde Finanzas.'} Consultar esta lista no modifica existencias.</p>
    </div><button type="button" className="inventory-receipt-refresh" disabled={loading || !session.companyId} onClick={() => setRefreshKey(value => value + 1)}>Actualizar</button></div>
    <AccessPanel session={session} onLogin={onLogin} onLogout={onLogout} onTenantChange={onTenantChange} onCompanyChange={onCompanyChange} onRetry={onRetrySession}/>
    {session.status === 'signed-in' && session.companyId && <>
      <div className="inventory-product-filters">
        <label className="inventory-product-search"><span className="inventory-filter-label">Buscar orden o proveedor</span><input type="search" value={search} onChange={event => setSearch(event.target.value)} placeholder="Ej. OC-2026-094"/></label>
        <label className="inventory-status-filter"><span>Estado de la orden</span><select value={selectedStatus} onChange={event => setSelectedStatus(event.target.value)}><option value="">Todos los estados</option>{RECEIPT_STATUSES.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
        <label className="inventory-product-date-filter"><span>Orden desde</span><input type="date" value={dateFrom} max={dateTo || undefined} onChange={event => setDateFrom(event.target.value)}/></label>
        <label className="inventory-product-date-filter"><span>Orden hasta</span><input type="date" value={dateTo} min={dateFrom || undefined} onChange={event => setDateTo(event.target.value)}/></label>
        <label className="inventory-product-date-filter"><span>{isEntries ? 'Nodo' : 'Filtrar por nodo'}</span><select value={selectedNodeId} onChange={event => setSelectedNodeId(event.target.value)} disabled={nodesLoading || !nodes.length}><option value="">Todos los nodos</option>{nodes.map(node => <option key={node.id} value={node.id}>{nodeLabel(node)}</option>)}</select></label>
        <button type="button" onClick={() => { setDateFrom(''); setDateTo(''); setSelectedNodeId(''); setSelectedStatus(''); }} disabled={!dateFrom && !dateTo && !selectedNodeId && !selectedStatus}>Restablecer filtros</button>
        <span className="inventory-products-scope">{loading ? 'Consultando…' : `${rows.length} órdenes`}</span>
      </div>
      {nodesLoading && <p className="inventory-products-scope" role="status">Cargando nodos de la empresa…</p>}
      {isEntries && !nodesLoading && !nodesError && !nodes.length && <p className="inventory-products-scope">No hay nodos disponibles para esta empresa.</p>}
      {nodesError && <p className="inventory-date-error" role="alert">{nodesError}</p>}
      {nodeAssociationMissing && <p className="inventory-date-error" role="alert">Compras aún no devuelve el nodo asociado a las órdenes; no se puede aplicar este filtro hasta actualizar ese servicio.</p>}
      {invalidDateRange && <p className="inventory-date-error" role="alert">La fecha inicial debe ser anterior o igual a la fecha final.</p>}
      {loadError && <p className="inventory-date-error" role="alert">{loadError}</p>}
      <div className="inventory-table-scroll" role="region" aria-label={title} tabIndex={0}>
        <table><caption className="inventory-sr-only">{isPending ? 'Órdenes pendientes de recepción' : 'Recepciones completadas'}, leídas desde Compras</caption>
          <thead><tr><th scope="col">#</th><th scope="col">Orden de compra</th><th scope="col">Fecha</th><th scope="col">Proveedor</th><th scope="col">Nodo</th><th scope="col">Origen</th>{!isPending && <th scope="col">Importe</th>}<th scope="col">Estado</th><th scope="col">Recepción</th></tr></thead>
          <tbody>{loading
            ? <tr><td colSpan={tableColumnCount}><div className="inventory-products-empty" role="status"><h3>Cargando órdenes</h3><p>Consultando Compras para la empresa seleccionada…</p></div></td></tr>
            : rows.length ? rows.map((order, index) => <tr key={order.id} className="inventory-product-row" onClick={() => (isPending || isReceived) && setSelectedId(order.id)}>
              <td className="inventory-product-row-number">{index + 1}</td>
              <th scope="row"><strong>{orderReference(order)}</strong>{(isPending || isReceived) && <small>Ver información →</small>}</th>
              <td>{formatDate(order.date)}</td><td>{order.supplier || '—'}</td><td>{orderNodeLabel(order, nodes)}</td><td>{order.origin || '—'}</td>
              {!isPending && <td>{formatAmount(order.total, order.currency)}</td>}
              <td><span className="inventory-product-status inventory-product-status-good">{ORDER_STATUSES.find(([value]) => value === orderStatusKey(order.status))?.[1] || order.status || 'Sin estado'}</span></td>
              <td><span className={'inventory-product-status '+(isReceived ? 'inventory-product-status-good' : 'inventory-product-status-warning')}>{isReceived ? 'Recepción completada' : 'Pendiente de recepción'}</span></td>
            </tr>)
              : <tr><td colSpan={tableColumnCount}><div className="inventory-products-empty"><h3>{loadError ? 'No se pudieron cargar las órdenes' : nodeAssociationMissing ? 'Falta el nodo en las órdenes' : search || dateFrom || dateTo || selectedNodeId || selectedStatus ? 'Sin órdenes con estos filtros' : isPending ? 'No hay órdenes pendientes de recepción' : 'Aún no hay recepciones completadas'}</h3><p>{loadError ? 'Corrige la conexión con Compras y vuelve a actualizar.' : nodeAssociationMissing ? 'El API de Compras debe devolver el nodo de cada orden para filtrarlas.' : search || dateFrom || dateTo || selectedNodeId || selectedStatus ? 'Ajusta la búsqueda, el estado o el rango de fechas.' : isPending ? 'Las órdenes pasan a Recepciones recibidas después de completar conteo y cierre de factura.' : 'Las recepciones aparecen aquí después del cierre de conteo con factura adjunta.'}</p></div></td></tr>}
          </tbody>
        </table>
      </div>
    </>}
  </section>;
}
