import assert from 'node:assert/strict';
import test from 'node:test';
import { PHONE_COUNTRIES, PHONE_COUNTRIES_VERSION } from '../../../../../shared/phone/phone-countries.mjs';

test('shared telephone reference contains unique geographic regions with valid calling codes', () => {
  assert.equal(PHONE_COUNTRIES.length, 245);
  assert.equal(new Set(PHONE_COUNTRIES.map(item => item.country)).size, 245);
  assert.match(PHONE_COUNTRIES_VERSION, /^phonenumbers-/);
  for (const item of PHONE_COUNTRIES) {
    assert.match(item.country, /^[A-Z]{2}$/);
    assert.match(item.callingCode, /^[1-9][0-9]{0,2}$/);
    assert.ok(item.nameEs.trim()); assert.ok(item.namePt.trim());
  }
});
test('shared calling codes are preserved and Portugal/Venezuela use their real prefixes', () => {
  const code = country => PHONE_COUNTRIES.find(item => item.country === country)?.callingCode;
  assert.equal(code('PT'), '351'); assert.equal(code('VE'), '58');
  assert.equal(code('US'), '1'); assert.equal(code('CA'), '1');
});
test('reference cannot be mutated by consumers or poisoned through customer storage', () => {
  assert.ok(Object.isFrozen(PHONE_COUNTRIES));
  assert.ok(PHONE_COUNTRIES.every(item => Object.isFrozen(item)));
  assert.throws(() => { PHONE_COUNTRIES[0].callingCode = '0'; }, TypeError);
});
