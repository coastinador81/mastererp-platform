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
