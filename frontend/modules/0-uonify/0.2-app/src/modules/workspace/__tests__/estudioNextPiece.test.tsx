import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';

const get = vi.fn();
const put = vi.fn();
vi.mock('@/shared/api/client', () => ({ api: { get: (...a: unknown[]) => get(...a), put: (...a: unknown[]) => put(...a) } }));

import { EstudioNextPiece } from '../components/composer/EstudioNextPiece';
import { nextPieceLabel } from '../api/estudioNextPiece';

const SAVED = { kind: 'video', aspect: '16:9', model: 'auto', modelName: 'Auto (Uony)', duration: 8, durations: [4, 6, 8], estimateEur: '0.82' };
const option = (id: string, name: string, estimateEur: string | null, durations: number[] = []) =>
  ({ id, name, purpose: `Para qué sirve ${name}`, estimateEur, durations });
const MODELS = {
  image: [option('auto', 'Auto (Uony)', '0.09'), option('gemini-nano-banana-3', 'Nano Banana 3', '0.09')],
  video: [option('auto', 'Auto (Uony)', '0.82', [4, 6, 8]), option('veo-3.1-generate-001', 'Veo 3.1', '3.22', [4, 6, 8]),
    option('veo-3.1-fast-generate-001', 'Veo 3.1 Fast', '0.82', [4, 6, 8])],
  voice: [option('auto', 'Auto (Uony)', null), option('gemini-2.5-flash-tts', 'Gemini 2.5 Flash TTS', null)],
  music: [option('auto', 'Auto (Uony)', null), option('lyria-3-clip-preview', 'Lyria 3 Clip (Preview)', null)],
};

function serve() {
  get.mockImplementation((url: string) => Promise.resolve(url.endsWith('/models') ? MODELS : SAVED));
}

describe('ajustes de la próxima pieza (como Flow)', () => {
  beforeEach(() => { get.mockReset(); put.mockReset(); });

  it('resume lo elegido en el chip', () => {
    expect(nextPieceLabel({ kind: 'image', aspect: '9:16', model: 'gemini-nano-banana-3', modelName: 'Nano Banana 3', duration: 8, durations: [4, 6, 8] })).toBe('Imagen · 9:16 · Nano Banana 3');
    expect(nextPieceLabel({ kind: 'video', aspect: '16:9', model: 'auto', duration: 6, durations: [4, 6, 8] })).toBe('Vídeo · 16:9 · 6 s · Auto (Uony)');
    expect(nextPieceLabel({ kind: 'video', aspect: '16:9', model: 'auto', modelName: 'Auto (Uony)', duration: 6, durations: [4, 6, 8], count: 3 })).toBe('Vídeo · 16:9 · 6 s · Auto (Uony) · x3');
    expect(nextPieceLabel({ kind: 'music', aspect: '16:9', model: 'auto', modelName: 'Auto (Uony)', duration: 8, durations: [4, 6, 8] })).toBe('Música · Auto (Uony)');
  });

  it('elige el modelo de una lista con nombre, precio y para qué sirve; sin Alta/Media/Baja', async () => {
    serve();
    put.mockImplementation((_url: string, body: object) => Promise.resolve({ ...body, durations: [4, 6, 8], estimateEur: '3.22', modelName: 'Veo 3.1' }));
    render(<EstudioNextPiece />);
    fireEvent.click(await screen.findByRole('button', { name: /Vídeo · 16:9 · 8 s · Auto \(Uony\)/ }));
    const panel = screen.getByRole('dialog', { name: 'Ajustes de la próxima pieza' });
    await screen.findByRole('radio', { name: /Veo 3.1 Fast/ });
    expect(panel.textContent).not.toMatch(/Alta|Media|Baja|Calidad/);
    const radios = screen.getAllByRole('radio');
    expect(radios[0].textContent).toContain('Auto (Uony)');
    expect(radios[1].textContent).toContain('≈ 3,22 €');
    expect(radios[1].textContent).toContain('Para qué sirve Veo 3.1');
    fireEvent.click(radios[1]);
    await waitFor(() => expect(put).toHaveBeenCalledWith('/uony/estudio/next-piece',
      { kind: 'video', aspect: '16:9', model: 'veo-3.1-generate-001', duration: 8, count: 1 }));
    expect(screen.getAllByRole('radio')[1].getAttribute('aria-checked')).toBe('true');
    fireEvent.click(screen.getByRole('button', { name: '4 s' }));
    await waitFor(() => expect(put).toHaveBeenLastCalledWith('/uony/estudio/next-piece',
      { kind: 'video', aspect: '16:9', model: 'veo-3.1-generate-001', duration: 4, count: 1 }));
    fireEvent.keyDown(document, { key: 'Escape' });
    expect(screen.queryByRole('dialog')).toBeNull();
  });

  it('voz y música: sus propios modelos, sin proporción ni versiones, y vuelve a Auto al cambiar de tipo', async () => {
    serve();
    put.mockImplementation((_url: string, body: object) => Promise.resolve({ ...body, durations: [4, 6, 8], estimateEur: null, modelName: 'Auto (Uony)' }));
    render(<EstudioNextPiece />);
    fireEvent.click(await screen.findByRole('button', { name: /Auto \(Uony\)/ }));
    fireEvent.click(screen.getByRole('button', { name: 'Música' }));
    await waitFor(() => expect(put).toHaveBeenCalledWith('/uony/estudio/next-piece',
      { kind: 'music', aspect: '16:9', model: 'auto', duration: 8, count: 1 }));
    expect(await screen.findByRole('radio', { name: /Lyria 3 Clip/ })).toBeTruthy();
    expect(screen.queryByRole('button', { name: '9:16' })).toBeNull();
    expect(screen.queryByRole('button', { name: 'x2' })).toBeNull();
    expect(screen.getByRole('dialog').textContent).toContain('Uony preparará una música');
  });

  it('si no se puede guardar vuelve a lo anterior y lo dice', async () => {
    serve();
    put.mockRejectedValue(new Error('500'));
    render(<EstudioNextPiece />);
    fireEvent.click(await screen.findByRole('button', { name: /Auto \(Uony\)/ }));
    fireEvent.click(await screen.findByRole('radio', { name: /Veo 3.1 Fast/ }));
    expect(await screen.findByRole('alert')).toHaveProperty('textContent', 'No se pudo guardar. Inténtalo de nuevo.');
    expect(screen.getAllByRole('radio')[0].getAttribute('aria-checked')).toBe('true');
  });

  it('el panel nunca es más alto que el sitio libre y, en la caja del inicio, se abre hacia abajo si arriba no cabe', async () => {
    serve();
    const rect = (top: number, bottom: number) => ({ top, bottom, left: 400, right: 800, width: 400, height: bottom - top, x: 400, y: top, toJSON: () => ({}) });
    const { container } = render(<div className="focus-hero"><div className="composer"><EstudioNextPiece /></div></div>);
    const chip = await screen.findByRole('button', { name: /Ajustes de la próxima pieza/ });
    chip.getBoundingClientRect = () => rect(400, 430);
    (container.querySelector('.composer') as HTMLElement).getBoundingClientRect = () => rect(300, 440);
    fireEvent.click(chip);
    const panel = await screen.findByRole('dialog', { name: 'Ajustes de la próxima pieza' });
    expect(panel).toHaveClass('composer-popover-below');
    expect(Number.parseInt(panel.style.maxHeight, 10)).toBeLessThanOrEqual(window.innerHeight - 440 - 30);
  });
});
