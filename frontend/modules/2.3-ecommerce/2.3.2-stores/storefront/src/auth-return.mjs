const SAFE_PATH = /^\/(?!\/)[^\\]*$/;
const PUBLIC_ROUTES = new Set(['/', '/account', '/addresses', '/cart', '/catalog', '/checkout', '/payment-result', '/help', '/notifications', '/offers', '/orders', '/payment-methods', '/privacy', '/profile', '/security']);
const DETAIL_ROUTE = /^\/(?:order|product)\/[^/]+$/;

export function safeAuthReturnPath(value) {
  if (typeof value !== 'string' || !SAFE_PATH.test(value)) return '/';
  const path = value.trim();
  if (!path || path.startsWith('/auth/callback')) return '/';
  const pathname = path.split(/[?#]/, 1)[0].replace(/\/$/, '') || '/';
  if (!PUBLIC_ROUTES.has(pathname) && !DETAIL_ROUTE.test(pathname)) return '/';
  return path;
}

export function currentAuthReturnPath(location) {
  if (!location) return '/';
  return safeAuthReturnPath(`${location.pathname || '/'}${location.search || ''}${location.hash || ''}`);
}

/** A retry on the OAuth callback must preserve the original shopping destination. */
export function authReturnPathForLogin(location, previous) {
  return location?.pathname === '/auth/callback' ? safeAuthReturnPath(previous) : currentAuthReturnPath(location);
}
