import { createEcommerceCache, workspaceCache } from './workspaceCache';

afterEach(() => vi.useRealTimers());

test('agrupa lecturas idénticas, protege las copias y expira las respuestas', async () => {
  vi.useFakeTimers();
  const cache = createEcommerceCache();
  const fetch = vi.fn(async () => ({ items: ['a'] }));
  const [first, second] = await Promise.all([
    cache.read('/orders?status=READY', {}, fetch),
    cache.read('/orders?status=READY', {}, fetch),
  ]) as { items: string[] }[];
  expect(fetch).toHaveBeenCalledTimes(1);
  first.items.push('local');
  expect(second.items).toEqual(['a']);
  await cache.read('/orders?status=NEW', {}, fetch);
  expect(fetch).toHaveBeenCalledTimes(2);

  vi.advanceTimersByTime(1_799_999);
  await cache.read('/orders?status=READY', {}, fetch);
  expect(fetch).toHaveBeenCalledTimes(2);
  vi.advanceTimersByTime(1);
  await cache.read('/orders?status=READY', {}, fetch);
  expect(fetch).toHaveBeenCalledTimes(3);
});

test('invalidar descarta lecturas pendientes y cambiar de empresa descarta la caché', async () => {
  const cache = workspaceCache('qa@example.test', 'company-a');
  expect(workspaceCache('qa@example.test', 'company-a')).toBe(cache);
  let finish!: (value: string) => void;
  const pending = cache.read('/orders', {}, () => new Promise(resolve => { finish = resolve; }));
  cache.invalidate();
  finish('anterior');
  await pending;
  expect(await cache.read('/orders', {}, async () => 'actual')).toBe('actual');

  const different = workspaceCache('qa@example.test', 'company-b');
  expect(different).not.toBe(cache);
  expect(await different.read('/orders', {}, async () => 'otra empresa')).toBe('otra empresa');
  workspaceCache(null, '');
});

test('un error no se reutiliza al volver a una pantalla', async () => {
  const cache = createEcommerceCache();
  await expect(cache.read('/stores', {}, async () => { throw new Error('No disponible'); })).rejects.toThrow('No disponible');
  expect(await cache.read('/stores', {}, async () => 'disponible')).toBe('disponible');
});
