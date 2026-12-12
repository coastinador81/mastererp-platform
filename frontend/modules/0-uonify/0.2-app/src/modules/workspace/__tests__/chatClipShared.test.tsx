import { act, renderHook, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import type { EstudioClipClient } from '../api/estudioClip';
import { useChatClip } from '../hooks/chatClip';
import type { EstudioCard } from '../model/estudioCard';

const QUOTE = '11111111-2222-4333-8444-555555555555';
const plan: EstudioCard = { kind: 'plan', threadId: 'estudio-clip:t1', title: 'Reloj', maxEur: '0,10', quoteId: QUOTE,
  meta: { format: 'Imagen', engineLabel: 'IA de Google' } };

describe('la Biblioteca se entera del «Crear» del chat sin recargar', () => {
  it('la otra tarjeta de la misma pieza vuelve a leer y pasa a «Creándose»', async () => {
    let status = 'quoted';
    const c = {
      quote: vi.fn(), status: vi.fn(), latest: vi.fn(), preview: vi.fn(), cloud: vi.fn(),
      quoteJob: vi.fn().mockImplementation(() => Promise.resolve({ quoteId: QUOTE, status, jobId: status === 'quoted' ? null : 'job-1' })),
      authorize: vi.fn().mockImplementation(() => { status = 'creating'; return Promise.resolve({ jobId: 'job-1', requestSha256: 'a'.repeat(64) }); }),
      confirm: vi.fn().mockResolvedValue({}),
    } as unknown as EstudioClipClient;
    const chat = renderHook(() => useChatClip({ plan, quoteId: QUOTE, client: c }));
    const library = renderHook(() => useChatClip({ plan, quoteId: QUOTE, client: c }));
    await waitFor(() => expect(chat.result.current.phase).toBe('plan'));
    await waitFor(() => expect(library.result.current.phase).toBe('plan'));
    act(() => chat.result.current.create());
    await waitFor(() => expect(library.result.current.phase).toBe('creating'));
    expect(c.authorize).toHaveBeenCalledTimes(1);
    chat.unmount();
    library.unmount();
  });

  it('el aviso de otra pieza no toca esta', async () => {
    const c = {
      quoteJob: vi.fn().mockResolvedValue({ quoteId: QUOTE, status: 'quoted', jobId: null }),
    } as unknown as EstudioClipClient;
    const { result } = renderHook(() => useChatClip({ plan, quoteId: QUOTE, client: c }));
    await waitFor(() => expect(result.current.phase).toBe('plan'));
    act(() => { window.dispatchEvent(new CustomEvent('uonify:estudio-piece-started', { detail: 'otra' })); });
    expect(c.quoteJob).toHaveBeenCalledTimes(1);
  });
});

describe('fallos pasajeros de lectura', () => {
  it('la Biblioteca vuelve a leer sola tras un fallo (API reiniciándose) y no se queda en error', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      const quoteJob = vi.fn()
        .mockRejectedValueOnce(new TypeError('Failed to fetch'))
        .mockResolvedValue({ quoteId: QUOTE, status: 'creating', jobId: 'job-1' });
      const c = { quoteJob } as unknown as EstudioClipClient;
      const { result } = renderHook(() => useChatClip({ plan, quoteId: QUOTE, client: c, retryReads: true }));
      await waitFor(() => expect(quoteJob).toHaveBeenCalledTimes(1));
      expect(result.current.phase).toBe('checking');
      await act(async () => { await vi.advanceTimersByTimeAsync(4100); });
      await waitFor(() => expect(result.current.phase).toBe('creating'));
    } finally {
      vi.useRealTimers();
    }
  });

  it('la tarjeta del chat sigue diciendo el error al momento', async () => {
    const c = { quoteJob: vi.fn().mockRejectedValue(new TypeError('Failed to fetch')) } as unknown as EstudioClipClient;
    const { result } = renderHook(() => useChatClip({ plan, quoteId: QUOTE, client: c }));
    await waitFor(() => expect(result.current.phase).toBe('error'));
  });
});
