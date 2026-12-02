const STRIPE_HOSTS = new Set(['connect.stripe.com']);

export async function startStripeOnboarding(workspace, setupMode) {
  const result = await workspace.request(
    `/v1/companies/${encodeURIComponent(workspace.company)}/nexus/payment-providers/stripe/onboarding`,
    {
      method: 'POST',
      headers: {
        'content-type': 'application/json',
        'x-tenant-id': workspace.tenant,
        'idempotency-key': crypto.randomUUID(),
      },
      body: JSON.stringify({
        schema_version: 'payment-provider-onboarding-v1',
        company_ref: workspace.company,
        provider_code: 'stripe',
        setup_mode: setupMode,
      }),
    },
  );
  if (result?.status !== 'ACTION_REQUIRED' || result.action?.type !== 'REDIRECT') {
    throw new Error('Stripe no devolvió una acción válida para continuar.');
  }
  const destination = new URL(result.action.url);
  if (destination.protocol !== 'https:' || !STRIPE_HOSTS.has(destination.hostname)) {
    throw new Error('NEXUS rechazó una dirección de Stripe no autorizada.');
  }
  return destination.href;
}

export function readStripeReturn(currentLocation = location, currentHistory = history) {
  const query = new URLSearchParams(currentLocation.search);
  const state = query.get('state');
  // Stripe states are opaque 32-byte values encoded as lowercase hex by NEXUS.
  // Cognito uses base64url state on the same callback path and must remain untouched.
  if (!/^[0-9a-f]{64}$/.test(state || '')) return null;
  const flow = query.get('stripe_flow');
  const result = {state, authorizationCode: query.get('code'), error: query.get('error'),
    flow: flow === 'refresh' ? 'refresh' : 'return'};
  currentHistory.replaceState(null, '', `${currentLocation.pathname}${currentLocation.hash || '#/payments'}`);
  return result;
}

export async function readStripeConnection(workspace) {
  const result = await workspace.request(
    `/v1/companies/${encodeURIComponent(workspace.company)}/nexus/payment-providers/stripe/connection`,
    {headers: {'x-tenant-id': workspace.tenant}},
  );
  if (result?.schema_version !== 'payment-provider-connection-v1'
      || !['DISCONNECTED', 'ACTION_REQUIRED', 'CONNECTED', 'ERROR', 'EXPIRED'].includes(result.status)) {
    throw new Error('NEXUS no devolvió un estado válido de Stripe.');
  }
  return result;
}

export async function resumeStripeOnboarding(workspace) {
  const result = await workspace.request(
    `/v1/companies/${encodeURIComponent(workspace.company)}/nexus/payment-providers/stripe/connection/resume`,
    {method: 'POST', headers: {'content-type': 'application/json', 'x-tenant-id': workspace.tenant,
      'idempotency-key': crypto.randomUUID()}, body: '{}'},
  );
  if (result?.status !== 'ACTION_REQUIRED' || result.action?.type !== 'REDIRECT') {
    throw new Error('Stripe no devolvió una continuación válida.');
  }
  const destination = new URL(result.action.url);
  if (destination.protocol !== 'https:' || !STRIPE_HOSTS.has(destination.hostname)) {
    throw new Error('NEXUS rechazó una dirección de Stripe no autorizada.');
  }
  return destination.href;
}

export async function disconnectStripeConnection(workspace, version) {
  const result = await workspace.request(
    `/v1/companies/${encodeURIComponent(workspace.company)}/nexus/payment-providers/stripe/connection`,
    {method: 'DELETE', headers: {'content-type': 'application/json', 'x-tenant-id': workspace.tenant,
      'idempotency-key': crypto.randomUUID()}, body: JSON.stringify({version})},
  );
  if (result?.schema_version !== 'payment-provider-connection-v1' || result.status !== 'DISCONNECTED') {
    throw new Error('NEXUS no pudo confirmar la desconexión de Stripe.');
  }
  return result;
}

export async function completeStripeOnboarding(workspace, returned) {
  if (returned.error) throw new Error(returned.error === 'access_denied'
    ? 'La autorización de Stripe fue cancelada. No se realizó ningún cambio.'
    : 'Stripe no pudo completar la autorización. Intenta nuevamente.');
  const result = await workspace.request(
    `/v1/companies/${encodeURIComponent(workspace.company)}/nexus/payment-providers/stripe/onboarding/complete`,
    {
      method: 'POST',
      headers: {'content-type': 'application/json', 'x-tenant-id': workspace.tenant,
        'idempotency-key': crypto.randomUUID()},
      body: JSON.stringify({schema_version: 'payment-provider-onboarding-v1',
        company_ref: workspace.company, provider_code: 'stripe', state: returned.state,
        ...(returned.authorizationCode ? {authorization_code: returned.authorizationCode} : {})}),
    },
  );
  if (!['CONNECTED', 'ACTION_REQUIRED'].includes(result?.status)) {
    throw new Error('NEXUS no pudo confirmar el estado de la cuenta Stripe.');
  }
  if (result.action?.url) {
    const destination = new URL(result.action.url);
    if (result.action.type !== 'REDIRECT' || destination.protocol !== 'https:'
        || !STRIPE_HOSTS.has(destination.hostname)) {
      throw new Error('NEXUS recibió una continuación de Stripe no autorizada.');
    }
  }
  return result;
}
