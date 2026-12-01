const STORAGE_KEY = 'mastererp.agentsApiBase';

export function getAgentsApiBase() {
  if (typeof window !== 'undefined' && window.AGENTS_API_BASE) {
    return String(window.AGENTS_API_BASE).replace(/\/$/, '');
  }
  try {
    const fromQuery = new URLSearchParams(location.search).get('api');
    if (fromQuery) {
      const clean = fromQuery.replace(/\/$/, '');
      localStorage.setItem(STORAGE_KEY, clean);
      return clean;
    }
  } catch {
    /* ignore */
  }
  return String(localStorage.getItem(STORAGE_KEY) || '').replace(/\/$/, '');
}

export function setAgentsApiBase(url) {
  const clean = String(url || '').trim().replace(/\/$/, '');
  if (clean) localStorage.setItem(STORAGE_KEY, clean);
  else localStorage.removeItem(STORAGE_KEY);
  return clean;
}

export function isAgentsApiConfigured() {
  return Boolean(getAgentsApiBase());
}
