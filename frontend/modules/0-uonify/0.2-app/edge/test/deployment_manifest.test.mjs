import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import test from 'node:test';
import { createManifest, fileChecksum, manifestMatches, parseManifest } from '../deployment_manifest.mjs';

test('crea y compara el contrato completo de cada objeto', () => {
  const folder = fs.mkdtempSync(path.join(os.tmpdir(), 'uonify-manifest-test-'));
  const file = path.join(folder, 'asset.js');
  fs.writeFileSync(file, 'contenido');
  const item = { key: 'assets/asset.js', checksum: fileChecksum(file), bytes: 9, type: 'text/javascript; charset=utf-8', cache: 'immutable' };
  const manifest = createManifest([item], 'abc');
  assert.equal(manifestMatches(item, manifest), true);
  assert.equal(manifestMatches({ ...item, cache: 'no-cache' }, manifest), false);
  assert.equal(manifestMatches({ ...item, bytes: 8 }, manifest), false);
  fs.rmSync(folder, { recursive: true });
});

test('rechaza versiones o estructuras desconocidas', () => {
  assert.equal(parseManifest(null), null);
  assert.equal(parseManifest({ version: 2, entries: {} }), null);
  assert.equal(parseManifest({ version: 1, entries: [] }), null);
  assert.deepEqual(parseManifest({ version: 1, entries: {} }), { version: 1, entries: {} });
});
