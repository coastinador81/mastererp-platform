import assert from 'node:assert/strict';
import test from 'node:test';
import { readPhoneCountryCache, writePhoneCountryCache } from './phone-country-cache.mjs';

const reference = { version: 'test-v1', maxAgeSeconds: 86400, items: [
  { country: 'US', callingCode: '1', nameEs: 'Estados Unidos', namePt: 'Estados Unidos' },
  { country: 'CA', callingCode: '1', nameEs: 'Canadá', namePt: 'Canadá' },
] };

test('shared prefixes retain separate countries and expired or corrupted cache is ignored', () => {
  let value;
  const storage = { getItem: () => value, setItem: (_, next) => { value = next; } };
  writePhoneCountryCache(storage, reference, 1000);
  assert.deepEqual(readPhoneCountryCache(storage, 2000), reference);
  assert.equal(readPhoneCountryCache(storage, 1000 + 86400_000), null);
  assert.equal(readPhoneCountryCache(storage, 500), null);
  value = '{invalid';
  assert.equal(readPhoneCountryCache(storage, 2000), null);
});

test('browser storage restrictions do not prevent reading an API response', () => {
  const storage = { getItem: () => { throw Error('blocked'); }, setItem: () => { throw Error('blocked'); } };
  assert.equal(readPhoneCountryCache(storage), null);
  assert.doesNotThrow(() => writePhoneCountryCache(storage, reference));
});
