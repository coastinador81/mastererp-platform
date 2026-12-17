import { authorizedIdentityFetch } from './vendor/auth/cognito.mjs';
import { assertStorefrontContext, storefrontConfig } from './config';
import { fetchWithTimeout } from './request-timeout.mjs';
import { singleFlight } from './single-flight.mjs';
import type { CartLine, CustomerAddress, CustomerOrder, CustomerPaymentMethod, CustomerProfile, DeliveryMethod, DeliveryQuote, PayerDetails, PaymentMethod, StorefrontCatalog } from './types';

export type AssistantReply = {
  conversation_id: string;
  message: string;
  product_ids?: string[];
  mercado?: { producto: string; cantidad?: string; product_id?: string | null; quantity?: number }[];
  accion?: string;
  compra?: { paso?: string; metodo_entrega?: string; pago?: string };
  receta_total?: number | null;
};

let checkoutKey = '';
let checkoutFingerprint = '';

const portalUrl = (path: string) => `${storefrontConfig.api}${path}?domain=${encodeURIComponent(storefrontConfig.domain)}`;
const portalOptions = (options: RequestInit = {}) => ({ ...options, headers: { 'X-Tenant-Id': storefrontConfig.tenant, ...options.headers } });

export async function loadCatalog(nodeId?: string, onCatalogProgress?: (catalog: StorefrontCatalog) => void): Promise<StorefrontCatalog> {
  assertStorefrontContext();
  const pageSize = 200;
  let offset = 0;
  let pagesLoaded = 0;
  let catalog: StorefrontCatalog | null = null;
  const receivedProductIds = new Set<string>();
  while (true) {
    const params = new URLSearchParams({ domain: storefrontConfig.domain, limit: String(pageSize), offset: String(offset) });
    if (nodeId) params.set('node_id', nodeId);
    const url = `${storefrontConfig.api}/v1/storefront/catalog?${params}`;
    const response = await fetchWithTimeout(fetch, url, { headers: { 'X-Tenant-Id': storefrontConfig.tenant } });
    const body = await response.json();
    if (!response.ok) throw new Error(body.error?.message || 'No se pudo abrir la tienda.');
    const page = body as StorefrontCatalog;
    const newProducts = page.products.filter(product => {
      if (receivedProductIds.has(product.id)) return false;
      receivedProductIds.add(product.id);
      return true;
    });
    if (catalog && page.products.length > 0 && newProducts.length === 0) {
      throw new Error('La paginación del catálogo no avanzó. Intenta nuevamente.');
    }
    if (!catalog) catalog = { ...page, products: newProducts };
    else catalog.products.push(...newProducts);
    pagesLoaded += 1;
    const currentCatalog = catalog as StorefrontCatalog;
    if (pagesLoaded === 1 || pagesLoaded % 5 === 0 || page.products.length < pageSize) onCatalogProgress?.(currentCatalog);
    if (page.products.length < pageSize) return currentCatalog;
    offset += page.products.length;
  }
}

export async function loadDeliveryMethods(nodeId: string): Promise<DeliveryMethod[]> {
  assertStorefrontContext();
  const url = `${storefrontConfig.api}/v1/storefront/delivery-methods?domain=${encodeURIComponent(storefrontConfig.domain)}&node_id=${encodeURIComponent(nodeId)}`;
  return singleFlight(`delivery-methods:${storefrontConfig.tenant}:${storefrontConfig.domain}:${nodeId}`, async () => {
    const response = await fetchWithTimeout(fetch, url, { headers: { 'X-Tenant-Id': storefrontConfig.tenant } });
    const body = await response.json();
    if (!response.ok) throw new Error(body.error?.message || 'No se pudieron consultar las opciones de entrega.');
    return (body.items || []) as DeliveryMethod[];
  });
}

export async function loadDeliveryQuote(nodeId: string, method: DeliveryMethod, subtotal: number, address: CustomerAddress | null): Promise<DeliveryQuote> {
  assertStorefrontContext();
  const payload = { domain: storefrontConfig.domain, node_id: nodeId, method_id: method.id, subtotal,
    delivery: method.type === 'PICKUP' ? {} : { address: address?.address, latitude: address?.latitude, longitude: address?.longitude } };
  const key = `delivery-quote:${storefrontConfig.tenant}:${JSON.stringify(payload)}`;
  return singleFlight(key, async () => {
    const response = await fetchWithTimeout(fetch, `${storefrontConfig.api}/v1/storefront/delivery-quotes`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Tenant-Id': storefrontConfig.tenant },
      body: JSON.stringify(payload),
    });
    const body = await response.json();
    if (!response.ok) throw new Error(body.error?.message || 'No se pudo calcular la entrega.');
    return body as DeliveryQuote;
  });
}

const assistantPath = process.env.EXPO_PUBLIC_STOREFRONT_ASSISTANT_PATH?.trim() || '';
export const assistantConfigured = Boolean(assistantPath || storefrontConfig.agent);

type AgentSession = {
  historial: { rol: string; texto: string }[];
  anterior: Record<string, unknown> | null;
};

const agentSessions = new Map<string, AgentSession>();

export async function sendAssistantMessage(message: string, conversationId?: string, nodeId?: string): Promise<AssistantReply> {
  assertStorefrontContext();
  if (storefrontConfig.agent) {
    const id = conversationId || (typeof crypto !== 'undefined' && crypto.randomUUID ? crypto.randomUUID() : `agent-${Date.now()}`);
    const session = agentSessions.get(id) || { historial: [], anterior: null };
    const response = await fetchWithTimeout(fetch, `${storefrontConfig.agent}/hablar`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        domain: storefrontConfig.domain,
        tenant_id: storefrontConfig.tenant,
        empresa_id: '',
        node_id: nodeId || '',
        mensaje: message,
        historial: session.historial.slice(-6),
        anterior: session.anterior,
      }),
    });
    const body = await response.json().catch(() => ({})) as {
      texto?: string;
      detalle?: string;
      mensaje?: string;
      accion?: string;
      compra?: { paso?: string; metodo_entrega?: string; pago?: string };
      receta?: {
        nombre?: string;
        tiempoMinutos?: number;
        porciones?: number;
        total?: number;
        mercado?: { producto?: string; cantidad?: string; product_id?: string | null; quantity?: number }[];
        pasos?: string[];
      } | null;
      productos?: { product_id?: string; quantity?: number }[];
    };
    if (!response.ok) throw new Error(body.detalle || body.mensaje || 'assistant_unavailable');
    const mercado = (body.receta?.mercado || []).map(item => ({
      producto: String(item.producto || ''),
      cantidad: item.cantidad,
      product_id: item.product_id || null,
      quantity: item.quantity || 1,
    })).filter(item => item.producto);
    const productIds = [
      ...(body.productos || []).map(item => item.product_id || ''),
      ...mercado.map(item => item.product_id || ''),
    ].filter(Boolean);
    const uniqueIds = [...new Set(productIds)];
    let text = String(body.texto || 'Listo.');
    if (body.receta?.nombre) {
      const meta = [
        body.receta.tiempoMinutos ? `${body.receta.tiempoMinutos} min` : '',
        body.receta.porciones ? `${body.receta.porciones} porciones` : '',
      ].filter(Boolean).join(' · ');
      text += `\n\n${body.receta.nombre}${meta ? ` (${meta})` : ''}`;
      if (mercado.length) {
        text += '\n' + mercado.map(item => `• ${item.producto}${item.cantidad ? ` — ${item.cantidad}` : ''}`).join('\n');
      }
      if (body.receta.total != null) text += `\nTotal estimado: $${body.receta.total}`;
      text += '\n\nSi te sirven, agrégalos al carrito desde las tarjetas o di “agregar todo”.';
    }
    session.historial = [
      ...session.historial,
      { rol: 'usuario', texto: message },
      { rol: 'cestia', texto: text },
    ].slice(-12);
    session.anterior = body.receta || session.anterior;
    agentSessions.set(id, session);
    return {
      conversation_id: id,
      message: text,
      product_ids: uniqueIds,
      mercado,
      accion: body.accion,
      compra: body.compra,
      receta_total: body.receta?.total ?? null,
    };
  }
  if (!assistantPath) throw new Error('assistant_not_configured');
  const path = assistantPath.startsWith('/') ? assistantPath : `/${assistantPath}`;
  const response = await fetchWithTimeout(fetch, `${storefrontConfig.api}${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-Tenant-Id': storefrontConfig.tenant },
    body: JSON.stringify({
      domain: storefrontConfig.domain,
      message,
      conversation_id: conversationId || undefined,
      node_id: nodeId || undefined,
    }),
  });
  const body = await response.json().catch(() => ({})) as Partial<AssistantReply> & { error?: { message?: string } };
  if (!response.ok || typeof body.message !== 'string' || typeof body.conversation_id !== 'string') {
    throw new Error(body.error?.message || 'assistant_unavailable');
  }
  return body as AssistantReply;
}

export async function loadProfile(): Promise<CustomerProfile> {
  return await authorizedIdentityFetch(portalUrl('/v1/storefront/me'), portalOptions()) as CustomerProfile;
}
export const saveProfile = (profile: Pick<CustomerProfile, 'name' | 'phone' | 'birthDate' | 'photoUrl' | 'phoneCountry'>) => authorizedIdentityFetch(portalUrl('/v1/storefront/me'), portalOptions({ method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(profile) })) as Promise<CustomerProfile>;
export const loadAddressSuggestions = async (query: string) => (await authorizedIdentityFetch(`${portalUrl('/v1/storefront/address-suggestions')}&q=${encodeURIComponent(query)}`, portalOptions()) as { items: { display_name: string; latitude: number; longitude: number }[] }).items;
export const loadAddresses = async () => (await authorizedIdentityFetch(portalUrl('/v1/storefront/me/addresses'), portalOptions()) as { items: CustomerAddress[] }).items;
export const saveAddress = (address: Omit<CustomerAddress, 'id' | 'version'>) => authorizedIdentityFetch(portalUrl('/v1/storefront/me/addresses'), portalOptions({ method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(address) }));
export const updateAddress = (address: CustomerAddress) => authorizedIdentityFetch(portalUrl(`/v1/storefront/me/addresses/${encodeURIComponent(address.id)}`), portalOptions({ method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(address) }));
export const loadPaymentMethods = async () => (await authorizedIdentityFetch(portalUrl('/v1/storefront/me/payment-methods'), portalOptions()) as { items: CustomerPaymentMethod[] }).items;
export const loadOrders = async () => (await authorizedIdentityFetch(`${portalUrl('/v1/storefront/orders')}&limit=100`, portalOptions()) as { items: CustomerOrder[] }).items;
export const loadOrder = (id: string) => authorizedIdentityFetch(portalUrl(`/v1/storefront/orders/${encodeURIComponent(id)}`), portalOptions()) as Promise<CustomerOrder>;
export async function submitCheckout(lines: CartLine[], address: CustomerAddress | null, paymentMethod: PaymentMethod, paymentReference?: string, payer?: PayerDetails, nodeId?: string, deliveryMethod?: DeliveryMethod | null, manualFields: Record<string,string> = {}) {
  assertStorefrontContext();
  const storageKey = `mastererp.storefront.checkout-key:${storefrontConfig.tenant}:${storefrontConfig.domain}`;
  const detail = {
    items: lines.map(({ product, quantity, variant }) => ({ product_id: product.id, quantity, variant_key: variant?.key })),
    node_id: nodeId,
    delivery: deliveryMethod?.type === 'PICKUP' ? {} : {
      address: address?.address, label: address?.label, zone: address?.zone, unit: address?.unit,
      reference: address?.reference, latitude: address?.latitude, longitude: address?.longitude,
    },
    delivery_method: deliveryMethod?.type === 'PICKUP' ? 'pickup' : 'realtime',
    delivery_method_id: deliveryMethod?.id,
    payment_method: paymentMethod.startsWith('custom:') ? 'custom' : paymentMethod,
    payment_method_id: paymentMethod.startsWith('custom:') ? paymentMethod.slice(7) : undefined,
    payment_reference: paymentReference || undefined,
    ...(paymentMethod.startsWith('custom:') ? {payment_fields: manualFields} : {}),
  };
  const requestBody = { domain: storefrontConfig.domain, ...detail,
    payer: paymentMethod === 'mobile' || paymentMethod === 'transfer' ? payer : undefined };
  const fingerprint = JSON.stringify(requestBody);
  const fingerprintKey = `${storageKey}:fingerprint`;
  let key = typeof sessionStorage === 'undefined' ? checkoutKey : sessionStorage.getItem(storageKey) || '';
  const previousFingerprint = typeof sessionStorage === 'undefined'
    ? checkoutFingerprint : sessionStorage.getItem(fingerprintKey) || '';
  if (!key || previousFingerprint !== fingerprint) {
    key = `storefront-${crypto.randomUUID()}`;
    checkoutKey = key;
    checkoutFingerprint = fingerprint;
    if (typeof sessionStorage !== 'undefined') {
      sessionStorage.setItem(storageKey, key);
      sessionStorage.setItem(fingerprintKey, fingerprint);
    }
  }
  if (typeof window !== 'undefined' && typeof CustomEvent !== 'undefined') window.dispatchEvent(new CustomEvent('mastererp:checkout', { detail }));
  const result = await authorizedIdentityFetch(`${storefrontConfig.api}/v1/storefront/checkout`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'Idempotency-Key': key, 'X-Tenant-Id': storefrontConfig.tenant },
    body: JSON.stringify(requestBody),
  });
  if (paymentMethod !== 'stripe' && paymentMethod !== 'paypal') clearCheckoutKey(storageKey);
  return result as { id: string; number: string; total: number; currency: string; payment?:Record<string,unknown> };
}

export function clearCheckoutKey(storageKey = `mastererp.storefront.checkout-key:${storefrontConfig.tenant}:${storefrontConfig.domain}`) {
  checkoutKey = '';
  checkoutFingerprint = '';
  if (typeof sessionStorage !== 'undefined') {
    sessionStorage.removeItem(storageKey);
    sessionStorage.removeItem(`${storageKey}:fingerprint`);
  }
}

export async function createStripeCheckoutSession(orderId: string) {
  const result = await authorizedIdentityFetch(`${storefrontConfig.api}/v1/storefront/payments/stripe/sessions`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'Idempotency-Key': `stripe-${orderId}`, 'X-Tenant-Id': storefrontConfig.tenant },
    body: JSON.stringify({ schema_version: 'stripe-checkout-session-v1', order_id: orderId, domain: storefrontConfig.domain }),
  }) as { checkout_url: string };
  if (!result.checkout_url?.startsWith('https://checkout.stripe.com/')) throw new Error('Invalid Stripe Checkout URL');
  return result.checkout_url;
}

export const loadStripeCheckoutStatus = (orderId: string) => authorizedIdentityFetch(
  `${storefrontConfig.api}/v1/storefront/payments/stripe/orders/${encodeURIComponent(orderId)}?domain=${encodeURIComponent(storefrontConfig.domain)}`,
  { headers: { 'X-Tenant-Id': storefrontConfig.tenant } },
) as Promise<{ order_id: string; order_number: string; order_status: string; payment_status: string }>;

export async function createPayPalOrder(orderId: string) {
  const result = await authorizedIdentityFetch(`${storefrontConfig.api}/v1/storefront/payments/paypal/orders`, {
    method: 'POST', headers: {'Content-Type': 'application/json', 'X-Tenant-Id': storefrontConfig.tenant},
    body: JSON.stringify({order_id: orderId, domain: storefrontConfig.domain}),
  }) as {url: string};
  const url = new URL(result.url);
  if (url.protocol !== 'https:' || url.host !== 'www.sandbox.paypal.com' || url.username || url.password || url.hash) throw new Error('Invalid PayPal URL');
  return url.href;
}
export const loadPayPalStatus = (orderId: string, capture = false) => authorizedIdentityFetch(
  `${storefrontConfig.api}/v1/storefront/payments/paypal/orders/${encodeURIComponent(orderId)}${capture ? '/capture' : ''}`,
  {method: capture ? 'POST' : 'GET', headers: {'Content-Type': 'application/json', 'X-Tenant-Id': storefrontConfig.tenant},
    ...(capture ? {body: '{}'} : {})},
) as Promise<{order_id: string; order_number: string; order_status: string; payment_status: string}>;

export const reportOrderPayment = (id: string, version: number, reference: string, bank: string, key: string) => authorizedIdentityFetch(portalUrl(`/v1/storefront/orders/${encodeURIComponent(id)}`), portalOptions({ method: 'PATCH', headers: { 'Content-Type': 'application/json', 'Idempotency-Key': key }, body: JSON.stringify({ version, reference, bank }) })) as Promise<CustomerOrder>;
