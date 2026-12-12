import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';

const get = vi.fn();
const put = vi.fn();
vi.mock('@/shared/api/client', () => ({ api: { get: (...a: unknown[]) => get(...a), put: (...a: unknown[]) => put(...a) } }));

import { EstudioNextPiece } from '../components/composer/EstudioNextPiece';
import { nextPieceLabel } from '../api/estudioNextPiece';

const SAVED = { kind: 'video', aspect: '16:9', quality: 'media', duration: 8, durations: [4, 6, 8], estimateEur: '0.82' };

describe('ajustes de la próxima pieza', () => {
  beforeEach(() => { get.mockReset(); put.mockReset(); });

  it('resume lo elegido en el chip', () => {
    expect(nextPieceLabel({ kind: 'image', aspect: '9:16', quality: 'alta', duration: 8, durations: [4, 6, 8] })).toBe('Imagen · 9:16 · Calidad alta');
    expect(nextPieceLabel({ kind: 'video', aspect: '16:9', quality: 'media', duration: 6, durations: [4, 6, 8] })).toBe('Vídeo · 16:9 · 6 s · Calidad media');
    expect(nextPieceLabel({ kind: 'video', aspect: '16:9', quality: 'media', duration: 6, durations: [4, 6, 8], count: 3 })).toBe('Vídeo · 16:9 · 6 s · Calidad media · x3');
  });

  it('carga lo guardado y guarda cada cambio, sin nombres de modelo', async () => {
    get.mockResolvedValue(SAVED);
    put.mockImplementation((_url: string, body: object) => Promise.resolve({ ...body, durations: [4, 6, 8], estimateEur: '0.82' }));
    render(<EstudioNextPiece />);
    const chip = await screen.findByRole('button', { name: /Vídeo · 16:9 · 8 s · Calidad media/ });
    fireEvent.click(chip);
    const panel = screen.getByRole('dialog', { name: 'Ajustes de la próxima pieza' });
    expect(panel.textContent).not.toMatch(/veo|gemini|banana/i);
    expect(panel.textContent).toContain('Como máximo ≈ 0,82 € por pieza');
    fireEvent.click(screen.getByRole('button', { name: '9:16' }));
    await waitFor(() => expect(put).toHaveBeenCalledWith('/uony/estudio/next-piece', { kind: 'video', aspect: '9:16', quality: 'media', duration: 8, count: 1 }));
    fireEvent.click(screen.getByRole('button', { name: '4 s' }));
    await waitFor(() => expect(put).toHaveBeenLastCalledWith('/uony/estudio/next-piece', { kind: 'video', aspect: '9:16', quality: 'media', duration: 4, count: 1 }));
    fireEvent.click(screen.getByRole('button', { name: 'x3' }));
    await waitFor(() => expect(put).toHaveBeenLastCalledWith('/uony/estudio/next-piece', { kind: 'video', aspect: '9:16', quality: 'media', duration: 4, count: 3 }));
    expect(panel.textContent).toContain('(≈ 2,46 € las 3 versiones)');
    expect(panel.textContent).toContain('Uony une varios planos en el montaje');
    expect(screen.getByRole('button', { name: '9:16' }).getAttribute('aria-pressed')).toBe('true');
    fireEvent.keyDown(document, { key: 'Escape' });
    expect(screen.queryByRole('dialog')).toBeNull();
  });

  it('si no se puede guardar vuelve a lo anterior y lo dice', async () => {
    get.mockResolvedValue(SAVED);
    put.mockRejectedValue(new Error('500'));
    render(<EstudioNextPiece />);
    fireEvent.click(await screen.findByRole('button', { name: /Calidad media/ }));
    fireEvent.click(screen.getByRole('button', { name: /Alta/ }));
    expect(await screen.findByRole('alert')).toHaveProperty('textContent', 'No se pudo guardar. Inténtalo de nuevo.');
    expect(screen.getByRole('button', { name: /Media/ }).getAttribute('aria-pressed')).toBe('true');
  });
});
