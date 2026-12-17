/** Only provider callback fields cross the compatibility hostname; no session tokens. */
export function providerReturnUrl(current) {
  const query = new URLSearchParams(current.search);
  const stripe = /^[a-f0-9]{64}$/.test(query.get('state') || '');
  const paypal = /^[a-f0-9]{64}$/.test(query.get('paypal_state') || '')
    && /^[a-f0-9-]{36}$/i.test(query.get('paypal_company') || '');
  if (!stripe && !paypal) return null;
  const forwarded = new URLSearchParams();
  const keys = stripe ? ['state', 'code', 'error', 'stripe_flow']
    : ['paypal_state', 'paypal_company'];
  for (const key of keys) if (query.has(key)) forwarded.set(key, query.get(key));
  return `https://ai-dev.uonify.com/espacio/nexus?${forwarded}`;
}
