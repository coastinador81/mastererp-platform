import assert from 'node:assert/strict';
import test from 'node:test';
import { exportTranslationBatch, importTranslationBatch } from './translation-batch.mjs';

const id = 'storefront.00000000000000000001';
const catalogs = { 'es-ES': { [id]: 'Hola {name}' }, 'pt-PT': { [id]: 'Olá {name}' } };

test('export selects the requested source language independently from Spanish message IDs', () => {
  const batch = exportTranslationBatch(catalogs, 'pt-PT', 'es-ES');
  assert.equal(batch.entries[id].source, 'Olá {name}');
  assert.equal(batch.entries[id].translation, 'Hola {name}');
});

test('batch imports preserve reviewed overrides and do not copy unchanged shipped packages', () => {
  const batch = exportTranslationBatch(catalogs, 'es-ES', 'pt-PT');
  assert.deepEqual(importTranslationBatch(catalogs, batch, 'es-ES', 'pt-PT'), { 'pt-PT': {} });
  batch.entries[id].translation = 'Bom dia {name}';
  const existing = { 'pt-PT': { [id]: 'Texto revisto {name}' } };
  assert.equal(importTranslationBatch(catalogs, batch, 'es-ES', 'pt-PT', existing)['pt-PT'][id], existing['pt-PT'][id]);
  assert.equal(importTranslationBatch(catalogs, batch, 'es-ES', 'pt-PT')['pt-PT'][id], 'Bom dia {name}');
  batch.entries[id].translation = '';
  assert.deepEqual(importTranslationBatch(catalogs, batch, 'es-ES', 'pt-PT'), { 'pt-PT': {} });
});

test('wrong language pairs, obsolete originals and broken variables reject the entire batch', () => {
  const batch = exportTranslationBatch(catalogs, 'es-ES', 'pt-PT');
  assert.throws(() => importTranslationBatch(catalogs, batch, 'pt-PT', 'es-ES'));
  batch.entries[id].source = 'Old original';
  assert.throws(() => importTranslationBatch(catalogs, batch, 'es-ES', 'pt-PT'));
  batch.entries[id].source = 'Hola {name}'; batch.entries[id].translation = 'Olá {other}';
  assert.throws(() => importTranslationBatch(catalogs, batch, 'es-ES', 'pt-PT'));
  batch.entries = { '__proto__': {}, 'unknown': { source: 'x', translation: 'y' } };
  assert.throws(() => importTranslationBatch(catalogs, batch, 'es-ES', 'pt-PT'));
});
