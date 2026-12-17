import { isLocale, samePlaceholders } from './locales.mjs';

export function exportTranslationBatch(catalogs, sourceLocale, targetLocale, overrides = {}) {
  if (!isLocale(sourceLocale) || !isLocale(targetLocale)) throw new Error('Idioma no admitido.');
  const source = { ...catalogs[sourceLocale], ...overrides[sourceLocale] };
  const target = { ...catalogs[targetLocale], ...overrides[targetLocale] };
  return { version: 1, sourceLocale, targetLocale, entries: Object.fromEntries(
    Object.keys(source).sort().map(id => [id, { source: source[id], translation: target[id] || '' }]),
  ) };
}

/** An import only fills absent overrides. Reviewed custom text is never replaced. */
export function importTranslationBatch(catalogs, batch, sourceLocale, targetLocale, overrides = {}) {
  if (!batch || batch.version !== 1 || batch.sourceLocale !== sourceLocale || batch.targetLocale !== targetLocale
      || !isLocale(sourceLocale) || !isLocale(targetLocale) || !batch.entries
      || typeof batch.entries !== 'object' || Array.isArray(batch.entries)) throw new Error('El lote no corresponde a estos idiomas.');
  const source = { ...catalogs[sourceLocale], ...overrides[sourceLocale] };
  const current = { ...overrides[targetLocale] };
  if (Object.keys(batch.entries).length > 500) throw new Error('El lote supera 500 textos.');
  for (const [id, entry] of Object.entries(batch.entries)) {
    if (!Object.hasOwn(source, id) || entry?.source !== source[id] || typeof entry.translation !== 'string'
        || entry.translation.length > 4000 || entry.translation.trim() && !samePlaceholders(entry.source, entry.translation)) {
      throw new Error(`Texto desconocido, modificado o variables incompatibles: ${id}`);
    }
    if (entry.translation.trim() && !current[id]?.trim()
        && entry.translation !== catalogs[targetLocale]?.[id]) current[id] = entry.translation;
  }
  return { ...overrides, [targetLocale]: current };
}
