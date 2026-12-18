import { afterEach, describe, expect, it, vi } from 'vitest';
import { api } from '@/shared/api/client';
import { batchedClipQuoteJob } from '../api/estudioClip';

vi.mock('@/shared/api/config', () => ({ USE_MOCKS: false, API_BASE: '/api', apiUrl: (path: string) => `/api${path}` }));

const Q1 = '11111111-1111-4111-8111-111111111111';
const Q2 = '22222222-2222-4222-8222-222222222222';
const Q3 = '33333333-3333-4333-8333-333333333333';

describe('lecturas de la Biblioteca agrupadas (17-12-2026)', () => {
  afterEach(() => vi.restoreAllMocks());

  it('las lecturas del mismo instante viajan en UNA petición', async () => {
    const get = vi.spyOn(api, 'get').mockImplementation(async (route: string) => {
      if (route === '/uony/estudio/library/jobs') return { items: [
        { threadId: 'estudio-clip:t1', quoteId: Q1, status: 'quoted' },
        { threadId: 'estudio-clip:t2', quoteId: Q2, status: 'ready', jobId: 'job-2' },
      ] } as never;
      throw new Error(`inesperada ${route}`);
    });
    const [a, b] = await Promise.all([batchedClipQuoteJob('estudio-clip:t1', Q1), batchedClipQuoteJob('estudio-clip:t2', Q2)]);
    expect(a).toEqual({ quoteId: Q1, status: 'quoted' });
    expect(b).toEqual({ quoteId: Q2, status: 'ready', jobId: 'job-2' });
    expect(get).toHaveBeenCalledTimes(1);
    expect(get).toHaveBeenCalledWith('/uony/estudio/library/jobs', { params: { items: `estudio-clip:t1~${Q1},estudio-clip:t2~${Q2}` } });
  });

  it('una pieza con error, o el servidor sin la ruta nueva, se lee sola como antes', async () => {
    const get = vi.spyOn(api, 'get').mockImplementation(async (route: string) => {
      if (route === '/uony/estudio/library/jobs') return { items: [
        { threadId: 'estudio-clip:t1', quoteId: Q1, error: 'status_not_found' },
        { threadId: 'estudio-clip:t2', quoteId: Q2, status: 'quoted' },
      ] } as never;
      if (route.endsWith(`/quotes/${Q1}/job`)) return { quoteId: Q1, status: 'expired' } as never;
      throw new Error(`inesperada ${route}`);
    });
    const [a, b] = await Promise.all([batchedClipQuoteJob('estudio-clip:t1', Q1), batchedClipQuoteJob('estudio-clip:t2', Q2)]);
    expect(a.status).toBe('expired');
    expect(b.status).toBe('quoted');
    expect(get).toHaveBeenCalledTimes(2);
  });

  it('si la lectura agrupada falla, cada pieza se lee por su ruta de siempre', async () => {
    const get = vi.spyOn(api, 'get').mockImplementation(async (route: string) => {
      if (route === '/uony/estudio/library/jobs') throw new Error('404');
      const id = route.split('/quotes/')[1].split('/')[0];
      return { quoteId: id, status: 'quoted' } as never;
    });
    const all = await Promise.all([Q1, Q2, Q3].map(q => batchedClipQuoteJob('estudio-clip:t1', q)));
    expect(all.map(j => j.quoteId)).toEqual([Q1, Q2, Q3]);
    expect(get).toHaveBeenCalledTimes(4);
  });

  it('una lectura cancelada no espera a las demás', async () => {
    vi.spyOn(api, 'get').mockResolvedValue({ items: [] } as never);
    const ctrl = new AbortController();
    const read = batchedClipQuoteJob('estudio-clip:t1', Q1, ctrl.signal);
    ctrl.abort();
    await expect(read).rejects.toThrow();
  });
});
