/** Tab-local checkout choices only: no addresses, payer details, prices or tokens. */
const ttl = 30 * 60 * 1000;
const key = scope => `mastererp.storefront.checkout-draft:${scope}`;
const id = value => typeof value === 'string' && /^[a-zA-Z0-9:_-]{1,160}$/.test(value) ? value : '';
export function writeCheckoutDraft(storage, scope, choices, now = Date.now()) {
  try { storage?.setItem(key(scope), JSON.stringify({ version: 1, at: now, node: id(choices.node), delivery: id(choices.delivery), payment: id(choices.payment) })); } catch { /* Checkout still works when storage is unavailable. */ }
}
export function readCheckoutDraft(storage, scope, node, now = Date.now()) {
  try {
    const draft = JSON.parse(storage?.getItem(key(scope)) || 'null');
    if (!draft || draft.version !== 1 || !Number.isFinite(draft.at) || now < draft.at || now - draft.at > ttl || draft.node !== node) return null;
    return { node: id(draft.node), delivery: id(draft.delivery), payment: id(draft.payment) };
  } catch { return null; }
}
export function clearCheckoutDraft(storage, scope) {
  try { storage?.removeItem(key(scope)); } catch { /* No durable checkout state to clear. */ }
}
