import { storefrontConfig, storefrontScope } from './config';
import { ecommerceMessages } from '../../../src/message-catalogs.mjs';
import { resolveLocalization, translateMessage } from '../../../../../shared/i18n/locales.mjs';
import type { StoreConfiguration } from './types';
import { configureMoneyLocale } from './money';

/** Compatibility for stores not configured yet; persisted settings always win. */
export const legacyStoreLocale = storefrontConfig.domain === 'salascorreia.pt' ? 'pt-PT' : 'es-ES';
let localization = resolveLocalization(null, undefined, legacyStoreLocale);
let catalogs = ecommerceMessages;
export let isPortugueseStore = localization.locale === 'pt-PT';
export const storeLocale = () => localization.locale;
export const storeLocalization = () => localization;
export const localePreferenceKey = () => `mastererp.storefront.locale:${storefrontScope()}`;

function readPreference() {
  try { return typeof localStorage === 'undefined' ? undefined : localStorage.getItem(localePreferenceKey()) || undefined; }
  catch { return undefined; }
}

export function configureStoreLocalization(configuration?: StoreConfiguration, preferred = readPreference()) {
  localization = resolveLocalization(configuration, preferred, legacyStoreLocale);
  catalogs = Object.fromEntries(Object.entries(ecommerceMessages).map(([locale, messages]) =>
    [locale, { ...messages, ...configuration?.localization?.messages?.[locale] }])) as typeof ecommerceMessages;
  isPortugueseStore = localization.locale === 'pt-PT';
  configureMoneyLocale(localization.locale);
  return localization;
}

/** Two-argument calls remain only for interpolated legacy sentences pending extraction. */
export function storeCopy(message: string, legacySpanishOrVariables?: string | Record<string, string | number>, variables: Record<string, string | number> = {}) {
  if (typeof legacySpanishOrVariables === 'string') {
    return translateMessage({}, isPortugueseStore ? message : legacySpanishOrVariables, localization, variables);
  }
  return translateMessage(catalogs, message, localization, legacySpanishOrVariables || variables);
}
