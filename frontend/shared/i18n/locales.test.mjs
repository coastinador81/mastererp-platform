import assert from 'node:assert/strict';
import test from 'node:test';
import { resolveLocalization, translateMessage, samePlaceholders, storeLanguageOptions } from './locales.mjs';

test('the configured store language wins over legacy domain and device preferences', () => {
  const configuration = { localization: { baseLocale: 'pt-PT', enabledLocales: ['pt-PT', 'es-ES'] } };
  assert.equal(resolveLocalization(configuration, undefined, 'es-ES').locale, 'pt-PT');
  assert.equal(resolveLocalization(configuration, 'es-ES', 'es-ES').locale, 'es-ES');
  assert.equal(resolveLocalization(configuration, 'en-US').locale, 'pt-PT');
  assert.equal(resolveLocalization({ localization: { baseLocale: 'es-VE' } }, 'pt-PT', 'pt-PT').locale, 'es-VE');
});

test('invalid preferences cannot enable a language or change currency', () => {
  const settings = { currency: 'EUR', localization: { baseLocale: 'pt-PT', enabledLocales: ['bad', 'pt-PT'] } };
  assert.deepEqual(resolveLocalization(settings, 'bad').enabledLocales, ['pt-PT']);
  assert.equal(settings.currency, 'EUR');
  assert.equal(resolveLocalization(null).baseLocale, 'es-ES');
});

test('translations fall back to the store base and interpolate without evaluating markup', () => {
  const catalogs = { 'pt-PT': { 'Hola {name}': 'Olá {name}' } };
  assert.equal(translateMessage(catalogs, 'Hola {name}', { locale: 'es-ES', baseLocale: 'pt-PT' }, { name: '<script>' }), 'Olá <script>');
  assert.equal(translateMessage(catalogs, 'Sin entrada', { locale: 'pt-PT', baseLocale: 'pt-PT' }), 'Sin entrada');
  assert.equal(samePlaceholders('Hola {name}', 'Olá {other}'), false);
  assert.equal(samePlaceholders('{name}: {count}', '{count} · {name}'), true);
});

test('store selectors show one Spanish entry while retaining the configured regional locale', () => {
  assert.deepEqual(storeLanguageOptions({}).map(item => item.name), ['Español', 'Português']);
  const existing = {localization: {baseLocale: 'es-VE', enabledLocales: ['es-VE', 'es-ES', 'pt-PT']}};
  assert.deepEqual(storeLanguageOptions(existing).map(item => item.code), ['es-VE', 'pt-PT']);
  assert.equal(storeLanguageOptions({localization: {baseLocale: 'pt-PT', enabledLocales: ['pt-PT', 'es-VE']}})[0].code, 'es-VE');
});
