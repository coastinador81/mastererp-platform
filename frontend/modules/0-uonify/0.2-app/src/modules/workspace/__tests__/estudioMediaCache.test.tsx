import { act, renderHook, waitFor } from '@testing-library/react';
import { cachedEstudioMedia, prefetchEstudioMedia, resetEstudioMediaCache, useEstudioMediaSrc } from '../model/estudioMediaCache';

// Pasar de pieza a pieza al instante (12-12-2026): las piezas listas se bajan antes de que el cliente las abra.
describe('estudioMediaCache', () => {
  let created = 0;
  beforeEach(() => {
    resetEstudioMediaCache();
    created = 0;
    URL.createObjectURL = vi.fn(() => `blob:pieza-${++created}`);
    URL.revokeObjectURL = vi.fn();
  });
  afterEach(() => { vi.unstubAllGlobals(); });
  const ok = () => ({ ok: true, blob: async () => ({ size: 3 }) });

  it('baja cada pieza una sola vez y da su copia en memoria', async () => {
    const fetchMock = vi.fn(async () => ok());
    vi.stubGlobal('fetch', fetchMock);
    prefetchEstudioMedia(['/api/a/media', '/api/b/media', '/api/a/media', undefined]);
    prefetchEstudioMedia(['/api/a/media']);
    await waitFor(() => expect(cachedEstudioMedia('/api/b/media')).toBeDefined());
    expect(cachedEstudioMedia('/api/a/media')).toMatch(/^blob:/);
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it('si la bajada falla, el reproductor sigue con la URL normal', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => ({ ok: false })));
    prefetchEstudioMedia(['/api/c/media']);
    const { result } = renderHook(() => useEstudioMediaSrc('/api/c/media'));
    await act(async () => { await Promise.resolve(); });
    expect(cachedEstudioMedia('/api/c/media')).toBeUndefined();
    expect(result.current).toBe('/api/c/media');
  });

  it('usa la copia si ya está y no cambia la fuente con el vídeo en marcha', async () => {
    let release: (r: unknown) => void = () => undefined;
    vi.stubGlobal('fetch', vi.fn(() => new Promise<unknown>(resolve => { release = resolve; })));
    prefetchEstudioMedia(['/api/d/media']);
    const { result, rerender } = renderHook(({ src }) => useEstudioMediaSrc(src), { initialProps: { src: '/api/d/media' } });
    expect(result.current).toBe('/api/d/media');
    await act(async () => { release(ok()); });
    await waitFor(() => expect(cachedEstudioMedia('/api/d/media')).toBeDefined());
    rerender({ src: '/api/d/media' });
    expect(result.current).toBe('/api/d/media');
    const again = renderHook(() => useEstudioMediaSrc('/api/d/media'));
    expect(again.result.current).toBe(cachedEstudioMedia('/api/d/media'));
  });
});
