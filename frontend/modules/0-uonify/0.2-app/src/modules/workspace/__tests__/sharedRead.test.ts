import { afterEach, describe, expect, it, vi } from 'vitest';
import { SHARED_READ_MS, forgetSharedRead, sharedRead, withSignal } from '../api/sharedRead';

afterEach(() => forgetSharedRead());

describe('sharedRead', () => {
  it('reparte una lectura reciente y vuelve al servidor pasado el plazo o tras un cambio', async () => {
    let clock = 0;
    const read = vi.fn(async () => 'ok');
    await sharedRead('k', read, () => clock);
    clock = SHARED_READ_MS - 1;
    await sharedRead('k', read, () => clock);
    expect(read).toHaveBeenCalledTimes(1);
    forgetSharedRead('k');
    await sharedRead('k', read, () => clock);
    expect(read).toHaveBeenCalledTimes(2);
    clock += SHARED_READ_MS;
    await sharedRead('k', read, () => clock);
    expect(read).toHaveBeenCalledTimes(3);
  });

  it('no guarda un fallo', async () => {
    const read = vi.fn().mockRejectedValueOnce(new Error('x')).mockResolvedValue('ok');
    await expect(sharedRead('f', read)).rejects.toThrow('x');
    await expect(sharedRead('f', read)).resolves.toBe('ok');
  });

  it('quien se va deja de esperar sin cortar la lectura a los demás', async () => {
    const shared = sharedRead('s', async () => 'ok');
    const ctrl = new AbortController();
    const mine = withSignal(shared, ctrl.signal);
    ctrl.abort();
    await expect(mine).rejects.toThrow();
    await expect(withSignal(shared)).resolves.toBe('ok');
  });
});
