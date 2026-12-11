const KEY = 'mastererp.phone-countries:v1';
const MAX_AGE = 86400_000;

export function validPhoneCountries(value) {
  return typeof value?.version === 'string' && value.version.length < 100
    && Array.isArray(value.items) && value.items.length > 0 && value.items.length <= 300
    && value.items.every(item => /^[A-Z]{2}$/.test(item.country) && /^[1-9][0-9]{0,2}$/.test(item.callingCode)
      && typeof item.nameEs === 'string' && typeof item.namePt === 'string')
    && new Set(value.items.map(item => item.country)).size === value.items.length;
}

export function readPhoneCountryCache(storage, now = Date.now()) {
  try {
    const record = JSON.parse(storage?.getItem(KEY) || 'null');
    return record && Number.isFinite(record.savedAt) && record.savedAt <= now && now - record.savedAt < MAX_AGE
      && validPhoneCountries(record.reference) ? record.reference : null;
  } catch { return null; }
}

export function writePhoneCountryCache(storage, reference, now = Date.now()) {
  if (!validPhoneCountries(reference)) return;
  try { storage?.setItem(KEY, JSON.stringify({ reference, savedAt: now })); }
  catch { /* A blocked browser store must not prevent loading the reference. */ }
}
