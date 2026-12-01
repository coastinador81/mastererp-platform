const STORAGE_KEY = 'mastererp.agentsApiBase';

/** Bases fijas por host publicado (sin depender de ?api=). */
const HOST_DEFAULTS = {
  'agentes-dev.uonify.com': 'https://yszfycahocvpafwrdi7nvwe7ki0imkvh.lambda-url.us-west-1.on.aws',
};

function cleanBase(url) {
  return String(url || '')
    .trim()
    .replace(/\/$/, '');
}

export function getAgentsApiBase() {
  if (typeof window !== 'undefined' && window.AGENTS_API_BASE) {
    return cleanBase(window.AGENTS_API_BASE);
  }
  try {
    const fromQuery = new URLSearchParams(location.search).get('api');
    if (fromQuery) {
      const clean = cleanBase(fromQuery);
      localStorage.setItem(STORAGE_KEY, clean);
      return clean;
    }
  } catch {
    /* ignore */
  }
  try {
    const stored = cleanBase(localStorage.getItem(STORAGE_KEY) || '');
    if (stored) return stored;
  } catch {
    /* ignore */
  }
  try {
    const hostDefault = HOST_DEFAULTS[location.hostname];
    if (hostDefault) return cleanBase(hostDefault);
  } catch {
    /* ignore */
  }
  return '';
}

export function setAgentsApiBase(url) {
  const clean = cleanBase(url);
  if (clean) localStorage.setItem(STORAGE_KEY, clean);
  else localStorage.removeItem(STORAGE_KEY);
  return clean;
}

export function isAgentsApiConfigured() {
  return Boolean(getAgentsApiBase());
}
