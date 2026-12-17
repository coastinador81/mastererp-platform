import type { StorefrontCatalog } from './types';

const localeByCurrency: Record<string, string> = { EUR: 'pt-PT', VES: 'es-VE', USD: 'en-US' };
let activeLocale: string | undefined;
export function configureMoneyLocale(locale: string) { activeLocale = locale; }

export function storeCurrency(catalog: StorefrontCatalog | null | undefined) {
  const value = String(catalog?.store.configuration?.currency || 'USD').trim().toUpperCase();
  return /^[A-Z]{3}$/.test(value) ? value : 'USD';
}

export function formatStoreMoney(value: number, currency: string, locale?: string) {
  const normalized = /^[A-Z]{3}$/.test(currency) ? currency : 'USD';
  return new Intl.NumberFormat(locale || activeLocale || localeByCurrency[normalized] || 'es', {
    style: 'currency', currency: normalized,
  }).format(Number(value || 0));
}

export function currencySymbol(currency: string) {
  return new Intl.NumberFormat(activeLocale || localeByCurrency[currency] || 'es', {
    style: 'currency', currency, currencyDisplay: 'narrowSymbol', maximumFractionDigits: 0,
  }).formatToParts(0).find(part => part.type === 'currency')?.value || currency;
}
