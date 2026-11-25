import assert from 'node:assert/strict';
import test from 'node:test';
import { singleFlight } from './single-flight.mjs';

test('shares an in-flight request with the same key', async () => {
  let calls = 0;
  let release;
  const gate = new Promise((resolve) => { release = resolve; });
  const request = () => { calls += 1; return gate.then(() => ({ calls })); };
  const first = singleFlight('quote:one', request);
  const second = singleFlight('quote:one', request);
  assert.equal(first, second);
  assert.equal(calls, 0);
  await Promise.resolve();
  assert.equal(calls, 1);
  release();
  assert.deepEqual(await first, { calls: 1 });
});

test('allows a fresh request after the previous one settles', async () => {
  let calls = 0;
  assert.equal(await singleFlight('methods:one', async () => ++calls), 1);
  assert.equal(await singleFlight('methods:one', async () => ++calls), 2);
});

test('does not merge different request keys', async () => {
  let calls = 0;
  const values = await Promise.all([
    singleFlight('quote:a', async () => ++calls),
    singleFlight('quote:b', async () => ++calls),
  ]);
  assert.deepEqual(values, [1, 2]);
});
