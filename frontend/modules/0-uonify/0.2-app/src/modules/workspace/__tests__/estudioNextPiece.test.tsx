import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';

const get = vi.fn();
const put = vi.fn();
vi.mock('@/shared/api/client', () => ({ api: { get: (...a: unknown[]) => get(...a), put: (...a: unknown[]) => put(...a) } }));

import { EstudioNextPiece } from '../components/composer/EstudioNextPiece';
import { nextPieceLabel } from '../api/estudioNextPiece';

describe('ajustes de la próxima pieza', () => {
  beforeEach(() => { get.mockReset(); put.mockReset(); });

  it('resume lo elegido en el chip', () => {
    expect(nextPieceLabel({ kind: 'image', aspect: '9:16', quality: 'alta' })).toBe('Imagen · 9:16 · Calidad alta');
  });

  it('carga lo guardado y guarda cada cambio, sin nombres de modelo', async () => {
    get.mockResolvedValue({ kind: 'video', aspect: '16:9', quality: 'media' });
    put.mockImplementation((_url: string, body: unknown) => Promise.resolve(body));
    render(<EstudioNextPiece />);
    const chip = await screen.findByRole('button', { name: /Vídeo · 16:9 · Calidad media/ });
    fireEvent.click(chip);
    const panel = screen.getByRole('dialog', { name: 'Ajustes de la próxima pieza' });
    expect(panel.textContent).not.toMatch(/veo|gemini|banana/i);
    fireEvent.click(screen.getByRole('button', { name: '9:16' }));
    await waitFor(() => expect(put).toHaveBeenCalledWith('/uony/estudio/next-piece', { kind: 'video', aspect: '9:16', quality: 'media' }));
    expect(screen.getByRole('button', { name: '9:16' }).getAttribute('aria-pressed')).toBe('true');
    fireEvent.keyDown(document, { key: 'Escape' });
    expect(screen.queryByRole('dialog')).toBeNull();
  });

  it('si no se puede guardar vuelve a lo anterior y lo dice', async () => {
    get.mockResolvedValue({ kind: 'video', aspect: '16:9', quality: 'media' });
    put.mockRejectedValue(new Error('500'));
    render(<EstudioNextPiece />);
    fireEvent.click(await screen.findByRole('button', { name: /Calidad media/ }));
    fireEvent.click(screen.getByRole('button', { name: /Alta/ }));
    expect(await screen.findByRole('alert')).toHaveProperty('textContent', 'No se pudo guardar. Inténtalo de nuevo.');
    expect(screen.getByRole('button', { name: /Media/ }).getAttribute('aria-pressed')).toBe('true');
  });
});
