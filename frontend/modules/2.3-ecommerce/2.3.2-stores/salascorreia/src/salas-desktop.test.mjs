import test from 'node:test';
import assert from 'node:assert/strict';
import { isSalasDesktop } from './salas-desktop.mjs';
test('Salas desktop starts at 1024px and all mobile widths retain their current shell', () => {
  for (const width of [320, 375, 440, 768, 1023]) assert.equal(isSalasDesktop('web', width, 'salascorreia.pt'), false);
  for (const width of [1024, 1280, 1920]) assert.equal(isSalasDesktop('web', width, 'salascorreia.pt'), true);
});
test('TuMandaito, other stores and native apps keep their existing presentation', () => {
  for (const domain of ['tienda-dev.uonify.com', 'tumandaito.com', 'another.pt']) assert.equal(isSalasDesktop('web', 1920, domain), false);
  for (const platform of ['ios', 'android']) assert.equal(isSalasDesktop(platform, 1920, 'salascorreia.pt'), false);
  assert.equal(isSalasDesktop('web', NaN, 'salascorreia.pt'), false);
});
