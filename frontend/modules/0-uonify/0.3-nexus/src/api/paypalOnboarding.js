const base = workspace => `/v1/companies/${encodeURIComponent(workspace.company)}/nexus/payment-providers/paypal`;
export const paypalRequest = (workspace, path, method = 'GET', body) => workspace.request(base(workspace) + path, {
  method, headers: {'x-tenant-id': workspace.tenant, 'content-type': 'application/json',
    ...(method === 'POST' ? {'idempotency-key': crypto.randomUUID()} : {})},
  ...(body === undefined ? {} : {body: JSON.stringify(body)}),
});
export function paypalDestination(result) {
  if (result?.status !== 'ACTION_REQUIRED' || result?.action?.type !== 'REDIRECT') throw new Error('PayPal no devolvió una autorización válida.');
  const url = new URL(result.action.url);
  if (url.protocol !== 'https:' || url.host !== 'www.sandbox.paypal.com' || url.username || url.password || url.hash) {
    throw new Error('Dirección de PayPal no autorizada.');
  }
  return url.href;
}
export function paypalReturn(current = location) {
  const query = new URLSearchParams(current.search);
  const state = query.get('paypal_state'), company = query.get('paypal_company');
  return /^[a-f0-9]{64}$/.test(state || '') && /^[a-f0-9-]{36}$/i.test(company || '') ? {state, company} : null;
}
