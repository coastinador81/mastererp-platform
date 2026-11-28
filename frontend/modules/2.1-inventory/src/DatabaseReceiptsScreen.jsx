import React, { useEffect, useMemo, useState } from 'react';
import { loadInventoryNodes, loadPurchaseOrder, loadPurchaseOrders, saveReceiptStatus, sessionErrorMessage } from './inventory-receipts-api.js';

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
  if (error?.status === 409 && error?.code === 'invalid_state') return 'Ese cambio no corresponde al siguiente paso de recepción.';
  if (error?.status === 403) return 'Tu usuario no tiene permiso para actualizar el estado de recepción.';
  return error?.message || 'No se pudo guardar el estado de recepción.';
}

function orderStatusKey(value) {
  const status = String(value || '').trim().toLocaleLowerCase('es').normalize('NFD').replace(/[\u0300-\u036f]/g, '');
  if (['enviada', 'enviado', 'sent', 'issued'].includes(status)) return 'enviado';
  if (['aprobada', 'aprobado', 'approved'].includes(status)) return 'aprobado';
  if (['recibida', 'recibido', 'received'].includes(status)) return 'recibida';
  if (['transito', 'en transito', 'in transit', 'in_transit'].includes(status)) return 'transito';
  if (status.startsWith('recepcion') || status.startsWith('receiving') || status === 'partial_receipt') return 'recepcion';
  if (['completado', 'completada', 'completed'].includes(status)) return 'completado';
  return '';
}

const RECEIPT_STATUSES = [
  ['enviado', 'Enviado'],
  ['recibida', 'Recibida'],
  ['aprobado', 'Aprobado'],
  ['transito', 'Tránsito'],
  ['recepcion', 'Recepción'],
  ['completado', 'Completado'],
];
const RECEIPT_WORKFLOW_STATUSES = [
  ['aprobado', 'Aprobado'],
  ['enviado', 'Enviado'],
  ['transito', 'Tránsito'],
  ['recepcion', 'Recepción'],
  ['recibida', 'Recibida'],
  ['completado', 'Completado'],
];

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
  const [refreshKey, setRefreshKey] = useState(0);
  const isPending = view === 'recepciones-pendientes';

  useEffect(() => {
    if (!isPending || session.status !== 'signed-in' || !session.tenantId || !session.companyId) {
      setOrders([]);
      setLoadError('');
      setLoading(false);
      return undefined;
    }
    const controller = new AbortController();
    setLoading(true);
    setLoadError('');
    setSelectedId('');
    setSelectedOrder(null);
    loadPurchaseOrders(session.tenantId, session.companyId, controller.signal)
      .then(items => { if (!controller.signal.aborted) setOrders(items); })
      .catch(error => { if (!controller.signal.aborted) { if (error?.status === 401) onAuthExpired(); else setLoadError(sessionErrorMessage(error)); } })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [isPending, session.status, session.tenantId, session.companyId, refreshKey]);

  useEffect(() => {
    if (!isPending || session.status !== 'signed-in' || !session.tenantId || !session.companyId) {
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
  }, [isPending, session.status, session.tenantId, session.companyId, refreshKey]);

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
          total: order.total ?? summary?.total,
        };
        setSelectedOrder(combinedOrder);
        setReceiptStatusDraft(orderStatusKey(combinedOrder.status));
      })
      .catch(error => { if (!controller.signal.aborted) { if (error?.status === 401) onAuthExpired(); else setLoadError(sessionErrorMessage(error)); } })
      .finally(() => { if (!controller.signal.aborted) setDetailLoading(false); });
    return () => controller.abort();
  }, [selectedId, session.tenantId, session.companyId, orders]);

  const invalidDateRange = Boolean(dateFrom && dateTo && dateFrom > dateTo);
  const selectedNode = nodes.find(node => node.id === selectedNodeId);
  const nodeAssociationMissing = Boolean(selectedNodeId && orders.length && !orders.some(order => order.node_id || order.node));
  const rows = useMemo(() => orders.filter(order => {
    const status = orderStatusKey(order.status);
    if (!status || (selectedStatus && status !== selectedStatus)) return false;
    if (selectedNodeId && order.node_id !== selectedNodeId && normalizeNodeName(order.node) !== normalizeNodeName(nodeLabel(selectedNode || {}))) return false;
    const haystack = `${orderReference(order)} ${order.supplier || ''} ${order.status || ''} ${orderNodeLabel(order, nodes)} ${order.origin || ''} ${order.currency || ''}`.toLocaleLowerCase('es');
    return (!search || haystack.includes(search.trim().toLocaleLowerCase('es')))
      && (!dateFrom || order.date >= dateFrom)
      && (!dateTo || order.date <= dateTo);
  }), [orders, nodes, search, dateFrom, dateTo, selectedNodeId, selectedNode, selectedStatus]);
  const title = isPending ? 'Órdenes pendientes de recepción' : 'Recepciones recibidas';
  const currentReceiptStatus = orderStatusKey(selectedOrder?.status);
  const currentWorkflowIndex = RECEIPT_WORKFLOW_STATUSES.findIndex(([value]) => value === currentReceiptStatus);
  const editableWorkflowStatuses = currentWorkflowIndex < 0
    ? RECEIPT_WORKFLOW_STATUSES.slice(0, 1)
    : RECEIPT_WORKFLOW_STATUSES.slice(currentWorkflowIndex, currentWorkflowIndex + 2);
  if (currentReceiptStatus !== 'completado' && !editableWorkflowStatuses.some(([value]) => value === 'completado')) {
    editableWorkflowStatuses.push(RECEIPT_WORKFLOW_STATUSES.find(([value]) => value === 'completado'));
  }
  const canSaveReceiptStatus = Boolean(selectedOrder && receiptStatusDraft && receiptStatusDraft !== currentReceiptStatus && !statusSaving);

  async function saveCurrentReceiptStatus() {
    if (!canSaveReceiptStatus) return;
    setStatusSaving(true);
    setStatusMessage('');
    setStatusError('');
    try {
      const updated = await saveReceiptStatus(session.tenantId, session.companyId, selectedOrder.id, receiptStatusDraft, selectedOrder.receipt_version ?? 0);
      const status = updated.receipt_status || updated.status || receiptStatusDraft;
      setSelectedOrder(current => current ? { ...current, ...updated, status, receipt_version: updated.receipt_version ?? current.receipt_version ?? 0 } : current);
      setOrders(current => current.map(order => order.id === selectedOrder.id ? { ...order, status, receipt_version: updated.receipt_version ?? order.receipt_version ?? 0 } : order));
      setReceiptStatusDraft(orderStatusKey(status));
      setStatusMessage('Estado de recepción actualizado.');
    } catch (error) {
      if (error?.status === 401) onAuthExpired();
      else setStatusError(receiptStatusErrorMessage(error));
    } finally {
      setStatusSaving(false);
    }
  }

  if (isPending && selectedId) {
    const statusLabel = RECEIPT_STATUSES.find(([value]) => value === orderStatusKey(selectedOrder?.status))?.[1] || selectedOrder?.status || 'Sin estado';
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
          <article><span>Importe total</span><strong>{formatAmount(selectedOrder.total, selectedOrder.currency)}</strong></article>
        </div>
        <section className="inventory-receipt-lines" aria-label="Productos de la orden">
          <div className="inventory-products-heading"><div><p className="inventory-tactical-kicker">CONTENIDO</p><h3>Productos y cantidades</h3></div><span className="inventory-products-scope">{selectedOrder.lines?.length || 0} líneas</span></div>
          <div className="inventory-table-scroll"><table><caption className="inventory-sr-only">Productos y cantidades de la orden de compra</caption><thead><tr><th scope="col">#</th><th scope="col">Producto o descripción</th><th scope="col">Cantidad ordenada</th></tr></thead><tbody>{(selectedOrder.lines || []).map((line, index) => <tr key={`${selectedOrder.id}-${index}`}><td className="inventory-product-row-number">{index + 1}</td><th scope="row">{line.description || line.product_id || 'Producto sin descripción'}</th><td>{line.quantity_ordered ?? '—'}</td></tr>)}{!selectedOrder.lines?.length && <tr><td colSpan="3">La orden no contiene líneas visibles.</td></tr>}</tbody></table></div>
        </section>
        <section className="inventory-receipt-status-editor" aria-label="Actualizar estado de recepción">
          <div><p className="inventory-tactical-kicker">SEGUIMIENTO DE ALMACÉN</p><h3>Estado de recepción</h3><p>Actualiza el avance de esta orden desde almacén. Este cambio guarda el estado; no ajusta las existencias.</p></div>
          <div className="inventory-receipt-status-actions">
            <label><span>Nuevo estado</span><select value={receiptStatusDraft || currentReceiptStatus} onChange={event => { setReceiptStatusDraft(event.target.value); setStatusMessage(''); setStatusError(''); }} disabled={statusSaving || detailLoading || currentReceiptStatus === 'completado'}>
              {editableWorkflowStatuses.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
            </select></label>
            <button type="button" className="inventory-receipt-primary" onClick={saveCurrentReceiptStatus} disabled={!canSaveReceiptStatus}>{statusSaving ? 'Guardando…' : receiptStatusDraft === 'completado' ? 'Marcar completado' : 'Guardar estado'}</button>
          </div>
          {statusMessage && <p className="inventory-receipt-status-message" role="status">{statusMessage}</p>}
          {statusError && <p className="inventory-date-error" role="alert">{statusError}</p>}
        </section>
        {selectedOrder.receipt_validation?.reasons?.length > 0 && <div className="inventory-receipt-validation"><strong>Validación de recepción pendiente</strong><ul>{selectedOrder.receipt_validation.reasons.map(reason => <li key={reason.code}>{reason.message}</li>)}</ul></div>}
      </>}
    </section>;
  }

  if (!isPending) {
    return <section className="inventory-panel inventory-products">
      <div className="inventory-products-heading"><div>
        <p className="inventory-tactical-kicker">INVENTARIO · RECEPCIONES</p>
        <h2>{title}</h2>
        <p>Las órdenes se consultan en Compras; aquí aparecerán cuando Inventario registre su recepción.</p>
      </div></div>
      <div className="inventory-products-empty"><h3>Aún no hay recepciones registradas</h3><p>La consulta de órdenes no registra ni marca mercancía como recibida.</p></div>
    </section>;
  }

  return <section className="inventory-panel inventory-products">
    <div className="inventory-products-heading"><div>
      <p className="inventory-tactical-kicker">INVENTARIO · RECEPCIONES</p>
      <h2>{title}</h2>
      <p>Órdenes de compra leídas desde Finanzas. Consultar esta lista no modifica existencias.</p>
    </div><button type="button" className="inventory-receipt-refresh" disabled={loading || !session.companyId} onClick={() => setRefreshKey(value => value + 1)}>Actualizar</button></div>
    <AccessPanel session={session} onLogin={onLogin} onLogout={onLogout} onTenantChange={onTenantChange} onCompanyChange={onCompanyChange} onRetry={onRetrySession}/>
    {session.status === 'signed-in' && session.companyId && <>
      <div className="inventory-product-filters">
        <label className="inventory-product-search"><span className="inventory-filter-label">Buscar orden o proveedor</span><input type="search" value={search} onChange={event => setSearch(event.target.value)} placeholder="Ej. OC-2026-094"/></label>
        <label className="inventory-status-filter"><span>Estado de la orden</span><select value={selectedStatus} onChange={event => setSelectedStatus(event.target.value)}><option value="">Todos los estados</option>{RECEIPT_STATUSES.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
        <label className="inventory-product-date-filter"><span>Orden desde</span><input type="date" value={dateFrom} max={dateTo || undefined} onChange={event => setDateFrom(event.target.value)}/></label>
        <label className="inventory-product-date-filter"><span>Orden hasta</span><input type="date" value={dateTo} min={dateFrom || undefined} onChange={event => setDateTo(event.target.value)}/></label>
        <label className="inventory-product-date-filter"><span>Filtrar por nodo</span><select value={selectedNodeId} onChange={event => setSelectedNodeId(event.target.value)} disabled={nodesLoading || !nodes.length}><option value="">Todos los nodos</option>{nodes.map(node => <option key={node.id} value={node.id}>{nodeLabel(node)}</option>)}</select></label>
        <button type="button" onClick={() => { setDateFrom(''); setDateTo(''); setSelectedNodeId(''); setSelectedStatus(''); }} disabled={!dateFrom && !dateTo && !selectedNodeId && !selectedStatus}>Restablecer filtros</button>
        <span className="inventory-products-scope">{loading ? 'Consultando…' : `${rows.length} órdenes`}</span>
      </div>
      {nodesLoading && <p className="inventory-products-scope" role="status">Cargando nodos de la empresa…</p>}
      {nodesError && <p className="inventory-date-error" role="alert">{nodesError}</p>}
      {nodeAssociationMissing && <p className="inventory-date-error" role="alert">Compras aún no devuelve el nodo asociado a las órdenes; no se puede aplicar este filtro hasta actualizar ese servicio.</p>}
      {invalidDateRange && <p className="inventory-date-error" role="alert">La fecha inicial debe ser anterior o igual a la fecha final.</p>}
      {loadError && <p className="inventory-date-error" role="alert">{loadError}</p>}
      <div className="inventory-table-scroll" role="region" aria-label="Órdenes de compra pendientes de recepción" tabIndex={0}>
        <table><caption className="inventory-sr-only">Órdenes enviadas pendientes de recepción, leídas desde Compras</caption>
          <thead><tr><th scope="col">#</th><th scope="col">Orden de compra</th><th scope="col">Fecha</th><th scope="col">Proveedor</th><th scope="col">Nodo</th><th scope="col">Origen</th><th scope="col">Importe</th><th scope="col">Estado</th><th scope="col">Recepción</th></tr></thead>
          <tbody>{loading
            ? <tr><td colSpan="9"><div className="inventory-products-empty" role="status"><h3>Cargando órdenes</h3><p>Consultando Compras para la empresa seleccionada…</p></div></td></tr>
            : rows.length ? rows.map((order, index) => <tr key={order.id} className="inventory-product-row" onClick={() => setSelectedId(order.id)}>
              <td className="inventory-product-row-number">{index + 1}</td>
              <th scope="row"><button type="button" className="inventory-product-name-button" onClick={event => { event.stopPropagation(); setSelectedId(order.id); }}><strong>{orderReference(order)}</strong><small>Ver información →</small></button></th>
              <td>{formatDate(order.date)}</td><td>{order.supplier || '—'}</td><td>{orderNodeLabel(order, nodes)}</td><td>{order.origin || '—'}</td>
              <td>{formatAmount(order.total, order.currency)}</td>
              <td><span className="inventory-product-status inventory-product-status-good">{RECEIPT_STATUSES.find(([value]) => value === orderStatusKey(order.status))?.[1] || order.status || 'Sin estado'}</span></td>
              <td><span className="inventory-product-status inventory-product-status-warning">{orderStatusKey(order.status) === 'completado' || orderStatusKey(order.status) === 'recibida' ? 'Recepción registrada' : 'Pendiente de recepción'}</span></td>
            </tr>)
              : <tr><td colSpan="9"><div className="inventory-products-empty"><h3>{loadError ? 'No se pudieron cargar las órdenes' : nodeAssociationMissing ? 'Falta el nodo en las órdenes' : search || dateFrom || dateTo || selectedNodeId || selectedStatus ? 'Sin órdenes con estos filtros' : 'No hay órdenes pendientes de recepción'}</h3><p>{loadError ? 'Corrige la conexión con Compras y vuelve a actualizar.' : nodeAssociationMissing ? 'El API de Compras debe devolver el nodo de cada orden para filtrarlas.' : search || dateFrom || dateTo || selectedNodeId || selectedStatus ? 'Ajusta la búsqueda, el estado o el rango de fechas.' : 'Aquí aparecen las órdenes aprobadas y enviadas por Compras.'}</p></div></td></tr>}
          </tbody>
        </table>
      </div>
    </>}
  </section>;
}
