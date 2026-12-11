import assert from 'node:assert/strict';
import test from 'node:test';
import { orderSupportUrl } from './order-support.mjs';

test('WhatsApp opens the configured store number with only the order reference', () => {
  const url = new URL(orderSupportUrl('+351912345678', 'ORD-TEST', 'Preciso de ajuda com a encomenda'));
  assert.equal(url.origin, 'https://wa.me');
  assert.equal(url.pathname, '/351912345678');
  assert.equal(url.searchParams.get('text'), 'Preciso de ajuda com a encomenda ORD-TEST.');
});
test('missing numbers and arbitrary configured URLs never become support links', () => {
  for (const value of [undefined, null, '', '912345678', 'https://example.com', 'javascript:alert(1)', '+1?text=bad']) {
    assert.equal(orderSupportUrl(value, 'ORD-TEST', 'Ayuda'), null);
  }
});
test('special characters cannot escape the WhatsApp text parameter', () => {
  const url = new URL(orderSupportUrl('+584121234567', 'ORD-A&B', 'Hola & ayuda'));
  assert.equal([...url.searchParams.keys()].length, 1);
  assert.equal(url.searchParams.get('text'), 'Hola & ayuda ORD-A&B.');
});
