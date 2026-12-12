import { act, renderHook, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import type { EstudioElementsClient } from '../api/estudioElements';
import { useEstudioElements } from '../hooks/estudioElements';

vi.mock('@/modules/auth', () => ({ useSession: () => ({ user: { email: 'dueno@example.com' } }) }));
vi.mock('@/shared/api/config', () => ({ USE_MOCKS: false }));

describe('Elementos tras un fallo pasajero', () => {
  it('se vuelven a leer solos y aparecen sin pulsar «Reintentar»', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      const list = vi.fn()
        .mockRejectedValueOnce(new TypeError('Failed to fetch'))
        .mockResolvedValue([{ id: 'e1', type: 'product', name: '@Reloj', photoCount: 1 }]);
      const client = { list } as unknown as EstudioElementsClient;
      const { result } = renderHook(() => useEstudioElements(client));
      await waitFor(() => expect(result.current.failed).toBe(true));
      await act(async () => { await vi.advanceTimersByTimeAsync(4100); });
      await waitFor(() => expect(result.current.elements).toHaveLength(1));
      expect(result.current.failed).toBe(false);
    } finally {
      vi.useRealTimers();
    }
  });
});
