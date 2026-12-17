/**
 * Active application locale. Tenant defaults and server preferences arrive only
 * from an authorized ERP context. Explicit browser choices are isolated by
 * account and space; public-page preferences have their own device key.
 * Unsupported languages are never selected without a catalog.
 */
import { AVAILABLE_LOCALES, DEFAULT_LOCALE, isAvailable, isLocale, type Locale } from './locales';

const STORAGE_KEY = 'uonify.locale';
let activeStorageKey: string | null = STORAGE_KEY;

function readStored(key: string | null): Locale | null {
  try {
    const raw = key ? localStorage.getItem(key) : null;
    if (isLocale(raw) && isAvailable(raw)) return raw;
  } catch {
    // localStorage puede no estar disponible (ventana privada, bloqueo); se ignora.
  }
  return null;
}

let current: Locale = readStored(STORAGE_KEY) || DEFAULT_LOCALE;
const listeners = new Set<() => void>();

export function getLocale(): Locale {
  return current;
}

/** Fija el idioma activo si está disponible; devuelve el idioma resultante. */
export function setLocale(next: Locale): Locale {
  if (!AVAILABLE_LOCALES.includes(next)) return current;
  try {
    if (activeStorageKey) localStorage.setItem(activeStorageKey, next);
  } catch {
    // Sin persistencia: el cambio vale para esta sesión.
  }
  publish(next);
  return current;
}

function publish(next: Locale) {
  if (next === current) return;
  current = next;
  listeners.forEach(listener => listener());
}

function available(value?: string | null): Locale | null {
  const normalized = value === 'es' ? 'es-ES' : value;
  return isLocale(normalized) && isAvailable(normalized) ? normalized : null;
}

/** Tenant defaults do not overwrite explicit per-account, per-space preferences. */
export function applyContextLocale(tenant: string, account: string | null | undefined, base?: string, preferred?: string | null) {
  activeStorageKey = account ? `${STORAGE_KEY}:${encodeURIComponent(account.toLowerCase())}:${encodeURIComponent(tenant)}` : null;
  publish(readStored(activeStorageKey) || available(preferred) || available(base) || DEFAULT_LOCALE);
}

export function resetLocaleContext() {
  activeStorageKey = STORAGE_KEY;
  publish(readStored(STORAGE_KEY) || DEFAULT_LOCALE);
}

if (typeof window !== 'undefined') window.addEventListener('uonify:identity-changed', resetLocaleContext);

export function subscribeLocale(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}
