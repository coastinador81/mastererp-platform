import {
  ApiError,
  authorizedFetch,
  completeLogin,
  loadSpaces,
  login,
  logout,
  restoreSession,
} from '../../../shared/auth/cognito.mjs';
import baseAuthConfig from '../../0-uonify/auth-config.json';

const IDENTITY_API_URL = (import.meta.env.DEV ? '/__identity' : (import.meta.env.VITE_IDENTITY_API_URL || baseAuthConfig.apiUrl || '')).replace(/\/$/, '');
const isLocalFrontend = typeof window !== 'undefined' && ['localhost', '127.0.0.1'].includes(window.location.hostname);
const INVENTORY_API_URL = (import.meta.env.DEV || isLocalFrontend ? '/__inventory' : (import.meta.env.VITE_INVENTORY_API_URL || baseAuthConfig.adminApiUrl || '')).replace(/\/$/, '');
const RETURN_KEY = 'mastererp.inventory.return';
const SELECTION_KEY = 'mastererp.inventory.selection';

function authConfig() {
  return {
    clientId: import.meta.env.VITE_COGNITO_CLIENT_ID || baseAuthConfig.clientId,
    loginBaseUrl: import.meta.env.VITE_COGNITO_LOGIN_URL || baseAuthConfig.loginBaseUrl,
    callbackUrl: `${window.location.origin}/`,
    logoutUrl: `${window.location.origin}/`,
    apiUrl: IDENTITY_API_URL,
    scopes: baseAuthConfig.scopes,
  };
}

function restoreInventoryReturn() {
  const target = sessionStorage.getItem(RETURN_KEY);
  sessionStorage.removeItem(RETURN_KEY);
  if (target?.startsWith('/') && !target.startsWith('//')) {
    window.history.replaceState(null, '', target);
  }
}

function saveSelection(tenantId, companyId = '') {
  sessionStorage.setItem(SELECTION_KEY, JSON.stringify({ tenantId, companyId }));
}

function savedSelection() {
  try {
    return JSON.parse(sessionStorage.getItem(SELECTION_KEY) || '{}');
  } catch {
    sessionStorage.removeItem(SELECTION_KEY);
    return {};
  }
}

async function tenantContext(tenantId, signal) {
  const query = new URLSearchParams({ tenant_id: tenantId });
  const response = await authorizedFetch(`${IDENTITY_API_URL}/v1/uonify/spaces?${query}`, { signal });
  const context = response.context;
  if (context?.tenant_id !== tenantId || !Array.isArray(context.companies)) {
    throw new Error('No se pudo validar el espacio y sus empresas.');
  }
  return context;
}

export async function beginInventoryLogin() {
  const returnTo = `${window.location.pathname}${window.location.search}`;
  sessionStorage.setItem(RETURN_KEY, returnTo.startsWith('/') ? returnTo : '/');
  await login(authConfig());
}

export async function startInventorySession() {
  const config = authConfig();
  const query = new URLSearchParams(window.location.search);
  if (query.has('code') || query.has('error')) {
    await completeLogin(config, window.location.href);
    restoreInventoryReturn();
  } else if (!(await restoreSession(config))) {
    return { status: 'signed-out', spaces: [], tenantId: '', context: null, companyId: '' };
  }

  const spaces = await loadSpaces(config);
  const selection = savedSelection();
  const tenantId = spaces.some(space => space.id === selection.tenantId)
    ? selection.tenantId
    : spaces.length === 1 ? spaces[0].id : '';
  const context = tenantId ? await tenantContext(tenantId) : null;
  const companyId = context?.companies.some(company => company.id === selection.companyId)
    ? selection.companyId
    : context?.companies.length === 1 ? context.companies[0].id : '';
  if (tenantId) saveSelection(tenantId, companyId);
  return { status: 'signed-in', spaces, tenantId, context, companyId };
}

export async function selectInventoryTenant(spaces, tenantId) {
  if (!spaces.some(space => space.id === tenantId)) throw new Error('Selecciona un espacio disponible.');
  const context = await tenantContext(tenantId);
  const companyId = context.companies.length === 1 ? context.companies[0].id : '';
  saveSelection(tenantId, companyId);
  return { tenantId, context, companyId };
}

export function selectInventoryCompany(context, tenantId, companyId) {
  if (!context?.companies.some(company => company.id === companyId)) {
    throw new Error('Selecciona una empresa disponible.');
  }
  saveSelection(tenantId, companyId);
}

export function endInventorySession() {
  sessionStorage.removeItem(SELECTION_KEY);
  sessionStorage.removeItem(RETURN_KEY);
  logout(authConfig());
}

function receiptPurchasePath(companyId, purchaseOrderId) {
  const base = `${INVENTORY_API_URL}/v1/companies/${encodeURIComponent(companyId)}/inventory/receipts/orders`;
  return purchaseOrderId ? `${base}/${encodeURIComponent(purchaseOrderId)}` : base;
}

function financePurchasePath() {
  return `${INVENTORY_API_URL}/v1/administration/compras/ordenes`;
}

// Estado unificado (migración 135): valores femeninos compartidos con Finanzas.
const STATUS_ALIASES = {
  draft: 'borrador', aprobado: 'aprobada', approved: 'aprobada', enviado: 'enviada', sent: 'enviada', issued: 'enviada',
  en_transito: 'transito', in_transit: 'transito', en_recepcion: 'recepcion', receiving: 'recepcion', partial_receipt: 'recepcion',
  recibido: 'recibida', received: 'recibida', completado: 'completada', completed: 'completada',
};
const ORDER_STATUS_VALUES = ['borrador', 'enviada', 'recibida', 'aprobada', 'transito', 'recepcion', 'completada'];

export function normalizeOrderStatus(value) {
  const key = String(value || '').trim().toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/\s+/g, '_');
  const status = STATUS_ALIASES[key] || key;
  return ORDER_STATUS_VALUES.includes(status) ? status : '';
}

function normalizePurchaseOrder(order) {
  const rawStatus = order.receipt_status || order.status || order.estado;
  return {
    id: order.id,
    company_id: order.company_id,
    number: order.number ?? order.numero,
    date: order.date ?? order.fecha,
    supplier_id: order.supplier_id ?? order.proveedor_id,
    supplier: order.supplier ?? order.proveedor,
    status: normalizeOrderStatus(rawStatus) || rawStatus,
    purchase_status: normalizeOrderStatus(order.purchase_status || order.estado || order.status) || order.purchase_status || order.estado || order.status,
    receipt_version: order.receipt_version ?? order.status_version ?? order.estado_version ?? 0,
    origin: order.origin ?? order.origen,
    node_id: order.node_id ?? order.nodo_id,
    node: order.node ?? order.nodo,
    currency: order.currency ?? order.moneda,
    base_currency: order.base_currency ?? order.moneda_base,
    total: order.total,
    total_base: order.total_base,
  };
}

export async function loadPurchaseOrders(tenantId, companyId, signal) {
  async function loadPages(readPage) {
    const items = [];
    let after = '';
    do {
      const page = await readPage(after);
      items.push(...page.items);
      after = page.nextCursor || '';
      if (items.length >= 2000 && after) throw new Error('La consulta supera 2.000 órdenes. Reduce el volumen antes de continuar.');
    } while (after);
    return items;
  }

  const [financeOrders, receiptOrders] = await Promise.all([
    loadPages(async after => {
      const query = new URLSearchParams({ company_id: companyId, limit: '100' });
      if (after) query.set('after', after);
      const response = await authorizedFetch(`${financePurchasePath()}?${query}`, {
        signal,
        headers: { 'X-MasterERP-Tenant-Id': tenantId },
      });
      if (!Array.isArray(response.data?.items)) throw new Error('Finanzas devolvió una lista de órdenes inválida.');
      return { items: response.data.items, nextCursor: response.data.next_cursor };
    }),
    loadPages(async after => {
      const query = new URLSearchParams({ limit: '100' });
      if (after) query.set('after', after);
      const response = await authorizedFetch(`${receiptPurchasePath(companyId, '')}?${query}`, {
        signal,
        headers: { 'X-Tenant-Id': tenantId },
      });
      if (!Array.isArray(response.items)) throw new Error('Inventario devolvió una lista de estados inválida.');
      return { items: response.items, nextCursor: response.next_cursor };
    }),
  ]);
  const receiptStateById = new Map(receiptOrders.map(order => {
    const normalized = normalizePurchaseOrder(order);
    return [normalized.id, normalized];
  }));
  return financeOrders.map(order => {
    const normalized = normalizePurchaseOrder(order);
    const receipt = receiptStateById.get(normalized.id);
    return {
      ...normalized,
      status: receipt?.status || normalized.status,
      receipt_version: receipt?.receipt_version ?? normalized.receipt_version,
    };
  });
}

export async function loadPurchaseOrder(tenantId, companyId, orderId, signal) {
  const response = await authorizedFetch(receiptPurchasePath(companyId, orderId), {
    signal,
    headers: { 'X-Tenant-Id': tenantId },
  });
  if (!response.item) throw new Error('No se pudo cargar el detalle de la orden.');
  return { ...response.item, ...normalizePurchaseOrder(response.item) };
}

export async function saveReceiptStatus(tenantId, companyId, orderId, status, version) {
  const response = await authorizedFetch(receiptPurchasePath(companyId, orderId), {
    method: 'PATCH',
    headers: { 'X-Tenant-Id': tenantId, 'Content-Type': 'application/json' },
    body: JSON.stringify({ status: normalizeOrderStatus(status) || status, version }),
  });
  if (!response.item) throw new Error('No se pudo guardar el estado de la orden.');
  return { ...response.item, ...normalizePurchaseOrder(response.item) };
}

function inventoryPath(companyId, suffix) {
  return `${INVENTORY_API_URL}/v1/companies/${encodeURIComponent(companyId)}${suffix}`;
}

export async function loadInventoryNodes(tenantId, companyId, signal) {
  const response = await authorizedFetch(`${inventoryPath(companyId, '/nodes')}?limit=100`, {
    signal,
    headers: { 'X-Tenant-Id': tenantId },
  });
  if (!Array.isArray(response.items)) throw new Error('La respuesta de nodos no tiene el formato esperado.');
  return response.items;
}

export async function loadNodeInventory(tenantId, companyId, nodeId, signal) {
  const response = await authorizedFetch(`${inventoryPath(companyId, `/nodes/${encodeURIComponent(nodeId)}/inventory`)}?limit=200`, {
    signal,
    headers: { 'X-Tenant-Id': tenantId },
  });
  if (!Array.isArray(response.items)) throw new Error('La respuesta de existencias no tiene el formato esperado.');
  return response.items;
}

export function sessionErrorMessage(error) {
  if (error instanceof ApiError && error.status === 401) return 'La sesión venció. Inicia sesión nuevamente.';
  if (error instanceof ApiError && error.status === 403) return 'Tu usuario no tiene permiso de lectura de Compras para esta empresa.';
  return error?.message || 'No se pudieron consultar las órdenes de compra.';
}
