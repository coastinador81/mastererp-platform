import { renderHook } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { ESTUDIO_PIECE_STARTED } from '../hooks/chatClip';
import { PROJECTS_REFRESH_MS, useEstudioProjectsRefresh } from '../hooks/estudioProjectsRefresh';

afterEach(() => vi.useRealTimers());

describe('useEstudioProjectsRefresh', () => {
  it('no relee al montar, sí cuando llega un mensaje nuevo o cambia una pieza', () => {
    vi.useFakeTimers();
    const reload = vi.fn();
    const { rerender } = renderHook(({ m, p }) => useEstudioProjectsRefresh(reload, m, p), {
      initialProps: { m: 3, p: 'creandose' },
    });
    vi.advanceTimersByTime(PROJECTS_REFRESH_MS[1] + 10);
    expect(reload).not.toHaveBeenCalled();
    rerender({ m: 4, p: 'creandose' });
    vi.advanceTimersByTime(PROJECTS_REFRESH_MS[1] + 10);
    expect(reload).toHaveBeenCalledTimes(PROJECTS_REFRESH_MS.length);
    rerender({ m: 4, p: 'lista' });
    vi.advanceTimersByTime(PROJECTS_REFRESH_MS[1] + 10);
    expect(reload).toHaveBeenCalledTimes(PROJECTS_REFRESH_MS.length * 2);
  });

  it('relee cuando arranca una pieza', () => {
    const reload = vi.fn();
    renderHook(() => useEstudioProjectsRefresh(reload, 1, ''));
    window.dispatchEvent(new CustomEvent(ESTUDIO_PIECE_STARTED, { detail: 'q1' }));
    expect(reload).toHaveBeenCalledTimes(1);
  });
});
