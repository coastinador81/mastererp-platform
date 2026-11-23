import React, { useEffect, useMemo, useRef, useState } from 'react';
import { addNodeInventoryStock, loadInventoryNodes, loadNodeInventory, loadNodeInventoryProduct } from './inventory-receipts-api.js';

const formatQuantity = value => new Intl.NumberFormat('es-VE', { maximumFractionDigits: 6 }).format(Number(value || 0));
const nodeLabel = node => node.name || node.nombre || node.code || node.id;

function AccessPanel({ session, onLogin, onLogout, onTenantChange, onCompanyChange, onRetry }) {
  if (session.status === 'loading') return <div className="inventory-receipt-access" role="status">Comprobando la sesión de Inventario…</div>;
  if (session.status === 'signed-out') return <div className="inventory-receipt-access"><p>Inicia sesión con tu cuenta MasterERP para consultar el catálogo y las existencias autorizadas.</p><button type="button" className="inventory-receipt-primary" onClick={onLogin}>Iniciar sesión</button></div>;
  if (session.status === 'error') return <div className="inventory-receipt-access" role="alert"><p>{session.error}</p><button type="button" onClick={onRetry}>Reintentar</button></div>;
  if (!session.spaces.length) return <div className="inventory-receipt-access" role="status"><p>Tu cuenta no tiene espacios de MasterERP asignados.</p><button type="button" onClick={onLogout}>Cerrar sesión</button></div>;
  const companies = session.context?.companies || [];
  return <div className="inventory-receipt-access">
    {session.spaces.length > 1 ? <label><span>Espacio</span><select value={session.tenantId} onChange={event => onTenantChange(event.target.value)}><option value="">Selecciona un espacio</option>{session.spaces.map(space => <option key={space.id} value={space.id}>{space.name}</option>)}</select></label> : <span className="inventory-receipt-context">{session.spaces[0].name}</span>}
    {session.tenantId && companies.length > 1 ? <label><span>Empresa</span><select value={session.companyId} onChange={event => onCompanyChange(event.target.value)}><option value="">Selecciona una empresa</option>{companies.map(company => <option key={company.id} value={company.id}>{company.name}</option>)}</select></label> : session.companyId && companies.length === 1 ? <span className="inventory-receipt-context">{companies[0].name}</span> : null}
    {session.tenantId && !companies.length && <span className="inventory-receipt-context">No hay empresas autorizadas para consultar Inventario.</span>}
    <button type="button" className="inventory-receipt-logout" onClick={onLogout}>Cerrar sesión</button>
  </div>;
}

export default function ProductInventoryLiveScreen({ session, productId, onOpenProduct, onBack, onLogin, onLogout, onTenantChange, onCompanyChange, onRetrySession, onAuthExpired }) {
  const [nodes, setNodes] = useState([]);
  const [inventoryByNode, setInventoryByNode] = useState({});
  const [selectedNodeId, setSelectedNodeId] = useState('');
  const [search, setSearch] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [adjustmentNodeId, setAdjustmentNodeId] = useState('');
  const [adjustmentQuantity, setAdjustmentQuantity] = useState('');
  const [adjustmentReason, setAdjustmentReason] = useState('');
  const [adjustmentError, setAdjustmentError] = useState('');
  const [savingAdjustment, setSavingAdjustment] = useState(false);
  const [refreshKey, setRefreshKey] = useState(0);
  const canWriteInventory = session.context?.permissions?.includes('catalog.inventory.write') === true;
  const topScrollRef = useRef(null);
  const tableScrollRef = useRef(null);
  const tableRef = useRef(null);
  const [tableWidth, setTableWidth] = useState(1320);
  const authExpiredRef = useRef(onAuthExpired);
  useEffect(() => { authExpiredRef.current = onAuthExpired; }, [onAuthExpired]);
  useEffect(() => {
    setAdjustmentNodeId(''); setAdjustmentQuantity(''); setAdjustmentReason('');
    setAdjustmentError(''); setNotice('');
  }, [productId, session.tenantId, session.companyId]);

  useEffect(() => {
    if (session.status !== 'signed-in' || !session.tenantId || !session.companyId) {
      setNodes([]); setInventoryByNode({}); setLoading(false); setError('');
      return undefined;
    }
    const controller = new AbortController();
    setLoading(true); setError('');
    loadInventoryNodes(session.tenantId, session.companyId, controller.signal)
      .then(async availableNodes => {
        if (controller.signal.aborted) return;
        const results = await Promise.all(availableNodes.map(async node => [node.id, await loadNodeInventory(session.tenantId, session.companyId, node.id, controller.signal)]));
        if (controller.signal.aborted) return;
        setNodes(availableNodes);
        setInventoryByNode(Object.fromEntries(results));
        setSelectedNodeId(current => availableNodes.some(node => node.id === current) ? current : availableNodes[0]?.id || '');
      })
      .catch(loadError => {
        if (controller.signal.aborted) return;
        if (loadError?.status === 401) authExpiredRef.current();
        else setError(loadError?.status === 403 ? 'Tu usuario no tiene permiso de lectura de Inventario para esta empresa.' : loadError?.message || 'No se pudieron consultar las existencias.');
      })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [session.status, session.tenantId, session.companyId, refreshKey]);

  const allRows = useMemo(() => {
    const products = new Map();
    for (const node of nodes) {
      for (const item of inventoryByNode[node.id] || []) {
        const product = products.get(item.product_id) || { id: item.product_id, sku: item.product_code || '', name: item.product_name || '', category: item.category_name || item.category_ref || '', nodeStates: [] };
        const stock = Number(item.stock || 0);
        const reserved = Number(item.reserved || 0);
        product.nodeStates.push({ node, stock, reserved, available: stock - reserved, minimum: item.minimum_stock ?? null, alertTags: Array.isArray(item.alerts) ? item.alerts : [] });
        products.set(item.product_id, product);
      }
    }
    return [...products.values()].map(product => {
      const selectedStates = selectedNodeId ? product.nodeStates.filter(state => state.node.id === selectedNodeId) : product.nodeStates;
      const stock = selectedStates.reduce((sum, state) => sum + state.stock, 0);
      const reserved = selectedStates.reduce((sum, state) => sum + state.reserved, 0);
      const available = selectedStates.reduce((sum, state) => sum + state.available, 0);
      const minConfigured = selectedStates.length > 0 && selectedStates.every(state => state.minimum !== null && state.minimum !== undefined);
      const hasAlerts = selectedStates.some(state => state.alertTags.length || (state.minimum !== null && state.minimum !== undefined && state.available <= Number(state.minimum)));
      return { ...product, nodeStates: selectedStates, stock, reserved, available, minConfigured, status: hasAlerts ? 'Requiere atención' : minConfigured ? 'Normal' : 'Sin configurar', attentionNodeCount: selectedStates.filter(state => state.alertTags.length || (state.minimum !== null && state.minimum !== undefined && state.available <= Number(state.minimum))).length };
    }).sort((a, b) => a.name.localeCompare(b.name, 'es'));
  }, [nodes, inventoryByNode, selectedNodeId]);

  const visibleRows = allRows.filter(product => `${product.name} ${product.sku} ${product.category}`.toLocaleLowerCase('es').includes(search.trim().toLocaleLowerCase('es')));
  const selectedProduct = productId ? allRows.find(product => product.id === productId) : null;
  const scopeLabel = selectedNodeId ? nodeLabel(nodes.find(node => node.id === selectedNodeId) || { id: selectedNodeId }) : 'Todos los nodos';

  useEffect(() => {
    const table = tableRef.current;
    if (!table || typeof ResizeObserver === 'undefined') return undefined;
    const updateWidth = () => setTableWidth(table.scrollWidth);
    updateWidth();
    const observer = new ResizeObserver(updateWidth);
    observer.observe(table);
    return () => observer.disconnect();
  }, [visibleRows.length, productId]);

  const syncHorizontalScroll = (source, target) => event => {
    if (target.current && target.current.scrollLeft !== event.currentTarget.scrollLeft) target.current.scrollLeft = event.currentTarget.scrollLeft;
  };

  async function saveStockAddition(event, state, product) {
    event.preventDefault();
    const quantity = Number(adjustmentQuantity);
    if (!Number.isFinite(quantity) || quantity <= 0) {
      setAdjustmentError('Indica una cantidad mayor que cero.');
      return;
    }
    if (!adjustmentReason.trim()) {
      setAdjustmentError('Escribe el motivo del aumento.');
      return;
    }
    setSavingAdjustment(true); setAdjustmentError(''); setNotice('');
    try {
      const current = await loadNodeInventoryProduct(session.tenantId, session.companyId, state.node.id, product.id);
      const finalStock = Number(current.stock || 0) + quantity;
      await addNodeInventoryStock(session.tenantId, session.companyId, state.node.id, product.id, {
        stock: finalStock,
        version: Number(current.version ?? 0),
        reason: adjustmentReason.trim(),
      });
      setNotice(`Se agregaron ${formatQuantity(quantity)} unidades en ${nodeLabel(state.node)}. Stock final: ${formatQuantity(finalStock)}.`);
      setAdjustmentNodeId(''); setAdjustmentQuantity(''); setAdjustmentReason('');
      setRefreshKey(value => value + 1);
    } catch (saveError) {
      if (saveError?.status === 401) authExpiredRef.current();
      else if (saveError?.status === 403) setAdjustmentError('No tienes permiso para modificar existencias en este nodo.');
      else if (saveError?.status === 409) setAdjustmentError('El stock cambió o no admite este ajuste. Actualiza los datos e inténtalo de nuevo.');
      else setAdjustmentError('No se pudo guardar el aumento. Revisa la conexión e inténtalo de nuevo.');
    } finally { setSavingAdjustment(false); }
  }

  if (session.status !== 'signed-in' || !session.tenantId || !session.companyId) return <section className="inventory-panel inventory-products"><div className="inventory-products-heading"><div><p className="inventory-tactical-kicker">INVENTARIO · CATÁLOGO</p><h2>Existencias por producto</h2><p>Consulta productos del catálogo y sus existencias por nodo.</p></div></div><AccessPanel session={session} onLogin={onLogin} onLogout={onLogout} onTenantChange={onTenantChange} onCompanyChange={onCompanyChange} onRetry={onRetrySession}/></section>;

  if (productId) return <section className="inventory-panel inventory-products">
    <button type="button" className="inventory-product-back" onClick={onBack}>← Volver a productos</button>
    <div className="inventory-products-heading"><div><p className="inventory-tactical-kicker">INVENTARIO · EXISTENCIAS REALES</p><h2>{selectedProduct?.name || 'Detalle del producto'}</h2><p>{selectedProduct ? `SKU ${selectedProduct.sku || '—'} · ${selectedProduct.category || 'Categoría no informada por la API'}` : 'Consulta el stock de este producto en los nodos autorizados.'}</p></div><button type="button" onClick={() => setRefreshKey(value => value + 1)}>Actualizar</button></div>
    {error && <p className="inventory-live-error" role="alert">{error}</p>}
    {notice && <p className="inventory-stock-notice" role="status">{notice}</p>}
    {adjustmentError && <p className="inventory-live-error" role="alert">{adjustmentError}</p>}
    {loading ? <div className="inventory-products-empty" role="status">Cargando el detalle real del producto…</div> : selectedProduct ? <div className="inventory-table-scroll" role="region" aria-label={`Existencias de ${selectedProduct.name} por nodo`} tabIndex={0} aria-busy={loading}><table><caption className="inventory-sr-only">Existencias reales del producto desglosadas por nodo</caption><thead><tr><th scope="col">#</th><th scope="col">Nodo</th><th scope="col">Stock</th><th scope="col">Reservado</th><th scope="col">Disponible</th><th scope="col">Stock mínimo</th><th scope="col">Estado</th></tr></thead><tbody>{selectedProduct.nodeStates.map((state, index) => <React.Fragment key={state.node.id}><tr><td className="inventory-product-row-number">{index + 1}</td><th scope="row">{nodeLabel(state.node)}</th><td><div className="inventory-stock-cell"><strong>{formatQuantity(state.stock)}</strong>{canWriteInventory && <button type="button" className="inventory-stock-add-button" aria-expanded={adjustmentNodeId === state.node.id} aria-controls={`stock-add-${state.node.id}`} onClick={() => {setAdjustmentNodeId(current => current === state.node.id ? '' : state.node.id);setAdjustmentQuantity('');setAdjustmentReason('');setAdjustmentError('');}} disabled={savingAdjustment}>{adjustmentNodeId === state.node.id ? 'Cancelar' : '+ Agregar'}</button>}</div></td><td>{formatQuantity(state.reserved)}</td><td><strong>{formatQuantity(state.available)}</strong></td><td>{state.minimum == null ? '—' : formatQuantity(state.minimum)}</td><td>{state.alertTags.length ? state.alertTags.map((tag, tagIndex) => <span key={`${tag}-${tagIndex}`} className="inventory-product-status inventory-product-status-warning">{tag}</span>) : state.minimum == null ? <span className="inventory-product-status inventory-product-status-unconfigured">Sin configurar</span> : <span className="inventory-product-status inventory-product-status-good">{state.available <= Number(state.minimum) ? 'Stock bajo' : 'Normal'}</span>}</td></tr>{adjustmentNodeId === state.node.id && canWriteInventory && <tr className="inventory-stock-form-row"><td colSpan="7"><form id={`stock-add-${state.node.id}`} className="inventory-stock-add-form" onSubmit={event => saveStockAddition(event, state, selectedProduct)}><p className="inventory-stock-add-help">Borrador: el stock cambiará solo cuando guardes.</p><label>Unidades a agregar<input aria-label={`Unidades a agregar en ${nodeLabel(state.node)}`} type="number" min="0.000001" step="0.000001" value={adjustmentQuantity} onChange={event => setAdjustmentQuantity(event.target.value)} required disabled={savingAdjustment}/></label><label>Motivo<input aria-label={`Motivo del aumento en ${nodeLabel(state.node)}`} type="text" maxLength="500" value={adjustmentReason} onChange={event => setAdjustmentReason(event.target.value)} placeholder="Ej.: recepción o ajuste autorizado" required disabled={savingAdjustment}/></label><span className="inventory-stock-preview">Stock final: {formatQuantity(state.stock + (Number(adjustmentQuantity) || 0))}</span><button type="submit" className="inventory-stock-save-button" disabled={savingAdjustment || !adjustmentQuantity || Number(adjustmentQuantity) <= 0 || !adjustmentReason.trim()}>{savingAdjustment ? 'Guardando…' : 'Guardar aumento'}</button></form></td></tr>}</React.Fragment>)}</tbody></table></div> : !error && <div className="inventory-products-empty"><h3>Producto no disponible</h3><p>No aparece en el catálogo de esta empresa.</p></div>}
    <p className="inventory-products-note">El API actual no expone lotes ni fechas de vencimiento; esos estados se mostrarán cuando el origen real de lotes esté conectado.</p>
  </section>;

  return <section className="inventory-panel inventory-products">
    <div className="inventory-products-heading"><div><p className="inventory-tactical-kicker">INVENTARIO · EXISTENCIAS REALES</p><h2>Existencias por producto</h2><p>Catálogo y stock consultados con la sesión y empresa seleccionadas. Los datos que aún no devuelve la API aparecen vacíos.</p></div><button type="button" onClick={() => setRefreshKey(value => value + 1)} disabled={loading}>{loading ? 'Actualizando…' : 'Actualizar'}</button></div>
    <div className="inventory-product-filters"><div className="inventory-summary-filter"><span className="inventory-filter-label" id="live-products-scope">Alcance</span><div className="inventory-scope-toggle" role="group" aria-labelledby="live-products-scope"><button type="button" aria-pressed={!selectedNodeId} onClick={() => setSelectedNodeId('')}>Total</button><button type="button" aria-pressed={Boolean(selectedNodeId)} onClick={() => setSelectedNodeId(nodes[0]?.id || '')}>Por nodo</button></div></div>{selectedNodeId && <label className="inventory-node-filter"><span className="inventory-filter-label">Nodo</span><select value={selectedNodeId} onChange={event => setSelectedNodeId(event.target.value)}>{nodes.map(node => <option key={node.id} value={node.id}>{nodeLabel(node)}</option>)}</select></label>}<label className="inventory-product-search"><span className="inventory-filter-label">Buscar producto, SKU o categoría</span><input type="search" value={search} onChange={event => setSearch(event.target.value)} placeholder="Nombre o SKU"/></label><span className="inventory-products-scope">{scopeLabel} · {visibleRows.length} productos</span></div>
    {error && <p className="inventory-live-error" role="alert">{error}</p>}
    {!nodes.length && !loading && !error && <div className="inventory-products-empty"><h3>No hay nodos autorizados</h3><p>La cuenta no tiene nodos habilitados para esta empresa.</p></div>}
    <div ref={topScrollRef} className="inventory-table-top-scroll" role="region" aria-label="Desplazamiento horizontal de la tabla" tabIndex={0} onScroll={syncHorizontalScroll(topScrollRef, tableScrollRef)}><div style={{ width: `${tableWidth}px` }}/></div>
    <div ref={tableScrollRef} className="inventory-table-scroll" role="region" aria-label="Existencias reales por producto" tabIndex={0} aria-busy={loading} onScroll={syncHorizontalScroll(tableScrollRef, topScrollRef)}><table ref={tableRef}><caption className="inventory-sr-only">Catálogo real y existencias por producto y nodo</caption><thead><tr><th scope="col">#</th><th scope="col">SKU</th><th scope="col">Producto</th><th scope="col">Categoría</th><th scope="col">Stock</th><th scope="col">Reservado</th><th scope="col">Disponible</th><th scope="col">Stock mínimo</th><th scope="col">Costo</th><th scope="col">Valor inventario</th><th scope="col">Rotación</th><th scope="col">Promedio diario</th><th scope="col">Estado</th></tr></thead><tbody>{loading ? <tr><td colSpan="13"><div className="inventory-products-empty" role="status">Cargando productos y existencias reales…</div></td></tr> : visibleRows.length ? visibleRows.map((product, index) => <tr key={product.id} className="inventory-product-row" onClick={() => onOpenProduct(product)}><td className="inventory-product-row-number">{index + 1}</td><td><code className="inventory-sku-code">{product.sku || '—'}</code></td><th scope="row"><button type="button" className="inventory-product-name-button" onClick={event => { event.stopPropagation(); onOpenProduct(product); }}><strong>{product.name}</strong></button></th><td>{product.category || '—'}</td><td>{formatQuantity(product.stock)}</td><td>{formatQuantity(product.reserved)}</td><td><strong>{formatQuantity(product.available)}</strong></td><td>{product.minConfigured ? formatQuantity(product.nodeStates.reduce((sum, state) => sum + Number(state.minimum), 0)) : '—'}</td><td>—</td><td>—</td><td>—</td><td>—</td><td><div className="inventory-product-tags">{product.status === 'Sin configurar' ? <span className="inventory-product-status inventory-product-status-unconfigured">Sin configurar</span> : <span className={`inventory-product-status ${product.status === 'Normal' ? 'inventory-product-status-good' : 'inventory-product-status-warning'}`}>{product.status}</span>}{product.attentionNodeCount > 0 && <small>{product.attentionNodeCount} nodos con alerta</small>}</div></td></tr>) : !error && <tr><td colSpan="13"><div className="inventory-products-empty"><h3>No hay productos para mostrar</h3><p>Prueba con otro nodo o búsqueda.</p></div></td></tr>}</tbody></table></div>
    <p className="inventory-products-note">“Disponible” se calcula como stock físico menos reservado. El API devuelve hasta 200 productos por nodo. Categoría, stock mínimo, costo, ventas, lotes y vencimientos aún no forman parte de su respuesta, por eso no se rellenan con mocks.</p>
  </section>;
}
