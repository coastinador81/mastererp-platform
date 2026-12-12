import assert from 'node:assert/strict';
import test from 'node:test';
import { resolveBrandColors } from './brand-colors.mjs';
const defaults = { primary: '#003B71', accent: '#FFC928' };
test('configured store branding always wins over generic colors', () => {
  for (const branding of [{ primaryColor: '#adca00', secondaryColor: '#196922' }, { primaryColor: '#0d174c', secondaryColor: '#36bc00' }]) {
    const result = resolveBrandColors(branding, defaults);
    assert.equal(result.primary, branding.primaryColor);
    assert.equal(result.secondary, branding.secondaryColor);
  }
});
test('missing or invalid settings fall back independently without accepting CSS values', () => {
  assert.equal(resolveBrandColors(undefined, defaults).primary, defaults.primary);
  const result = resolveBrandColors({ primaryColor: 'url(https://invalid.test)', secondaryColor: '#196922' }, defaults);
  assert.equal(result.primary, defaults.primary); assert.equal(result.secondary, '#196922');
});
test('foreground follows actual light or dark store color', () => {
  assert.equal(resolveBrandColors({ primaryColor: '#adca00' }, defaults).onPrimary, '#000000');
  assert.equal(resolveBrandColors({ primaryColor: '#0d174c' }, defaults).onPrimary, '#ffffff');
});

test('TuMandaito restores the approved fixed palette while Salas stays dynamic', () => {
  const configured={primaryColor:'#adca00',secondaryColor:'#196922'};
  for(const name of ['tumandaito | Venezuela','TuMandaito']){
    const result=resolveBrandColors(configured,defaults,name);
    assert.equal(result.primary,'#003B71');assert.equal(result.secondary,'#FFC928');
    assert.equal(result.primarySoft,'#F7F8FA');
  }
  const salas=resolveBrandColors({primaryColor:'#0d174c',secondaryColor:'#36b500'},defaults,'Salas Correia');
  assert.equal(salas.primary,'#0d174c');assert.equal(salas.secondary,'#36b500');
});
