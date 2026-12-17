/** Region is part of the locale; currency is deliberately independent. */
export const LOCALES = Object.freeze([
  { code: 'es-ES', name: 'Español (España)' },
  { code: 'es-VE', name: 'Español (Venezuela)' },
  { code: 'pt-PT', name: 'Português (Portugal)' },
]);
export const DEFAULT_LOCALE = 'es-ES';

export function isLocale(value) {
  return LOCALES.some(locale => locale.code === value);
}

/** Explicit configuration always wins over the temporary legacy default. */
export function resolveLocalization(configuration, preferredLocale, legacyLocale = DEFAULT_LOCALE) {
  const configured = configuration?.localization;
  const baseLocale = isLocale(configured?.baseLocale) ? configured.baseLocale
    : isLocale(legacyLocale) ? legacyLocale : DEFAULT_LOCALE;
  const enabledLocales = [...new Set([baseLocale,
    ...(Array.isArray(configured?.enabledLocales) ? configured.enabledLocales.filter(isLocale) : []),
  ])];
  const locale = enabledLocales.includes(preferredLocale) ? preferredLocale : baseLocale;
  return { baseLocale, enabledLocales, locale };
}

/** Source messages use gettext-style IDs; the source language is not the tenant's language. */
export function translateMessage(catalogs, message, { locale, baseLocale }, variables = {}) {
  const text = catalogs[locale]?.[message] || catalogs[baseLocale]?.[message] || message;
  return text.replace(/\{([a-zA-Z][a-zA-Z0-9_]*)\}/g,
    (match, name) => Object.hasOwn(variables, name) ? String(variables[name]) : match);
}

export function samePlaceholders(source, translation) {
  const names = text => [...text.matchAll(/\{([a-zA-Z][a-zA-Z0-9_]*)\}/g)]
    .map(match => match[1]).sort().join(',');
  return names(source) === names(translation);
}

/** One entry per translated language; preserve the store's existing Spanish locale. */
export function storeLanguageOptions(configuration) {
  const { baseLocale, enabledLocales } = resolveLocalization(configuration);
  const spanish = baseLocale.startsWith('es-') ? baseLocale
    : enabledLocales.find(code => code.startsWith('es-')) || 'es-ES';
  return [
    { code: spanish, name: 'Español' },
    { code: 'pt-PT', name: 'Português' },
  ];
}
