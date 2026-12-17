import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, existsSync } from 'node:fs';
import { stripTypeScriptTypes } from 'node:module';
import { runInNewContext } from 'node:vm';
import { webImageUri } from './web-image-uri.mjs';

test('resuelve las dos formas de exportación de imágenes de Metro web', () => {
  assert.equal(webImageUri('/assets/banner.jpg'), '/assets/banner.jpg');
  assert.equal(webImageUri({uri:'/assets/banner.jpg', width:2172, height:724}), '/assets/banner.jpg');
  for (const value of [null, undefined, 42, {}, {uri:42}]) assert.equal(webImageUri(value), '');
});

test('el módulo de diez banners inicializa en web sin Image.resolveAssetSource', () => {
  const filename = new URL('./aisle-banners.ts', import.meta.url);
  const source = stripTypeScriptTypes(readFileSync(filename, 'utf8'))
    .replace(/^import[^;]+;/m, '').replace('export const aisleBanners', 'globalThis.aisleBanners');
  const required = [];
  const context = {webImageUri, require(path) {
    assert.ok(existsSync(new URL(path, filename)), path);
    required.push(path);
    // Metro's documented web export shape; no native Image API exists in this environment.
    return {uri:'/assets/' + path.split('/').at(-1), width:2172, height:724};
  }};
  runInNewContext(source, context);
  assert.equal(required.length, 10);
  assert.equal(new Set(required).size, 10);
  assert.equal(Object.keys(context.aisleBanners).length, 10);
  assert.ok(Object.values(context.aisleBanners).every(uri => uri.startsWith('/assets/')));
});
