import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import * as montage from '../api/estudioMontage';
import * as projects from '../api/estudioProjects';
import type { EstudioProject, EstudioProjectScene } from '../api/estudioProjects';
import { EstudioProjectStage } from '../components/views/EstudioProject';
import { useWorkspaceStore } from '../hooks/workspaceStore';

const scene = (n: number, extra: Partial<EstudioProjectScene> = {}): EstudioProjectScene => ({
  id: `s${n}`, position: n, title: `Plano ${n}`, direction: '', durationSec: 8, elements: [], trim: null,
  state: 'lista', stage: 'video', current: null,
  versions: [{ quoteId: `q${n}`, kind: 'video', chosen: true, state: 'lista', jobId: `job-${n}` }], ...extra,
});

const project = (scenes: EstudioProjectScene[], extra: Partial<EstudioProject> = {}): EstudioProject => ({
  id: 'p1', title: 'Anuncio del reloj', productLabel: null, aspect: '16:9', resolution: '720p',
  sceneCount: scenes.length, durationSec: scenes.length * 8, state: 'lista',
  progress: { done: scenes.length, total: scenes.length, creatingScene: null }, updatedAt: '2026-12-15T00:00:00Z',
  scenes, ...extra,
});

const pieces = [
  { quoteId: 'v9', title: 'Reloj girando', kind: 'video' as const },
  { quoteId: 'voz1', title: 'Locución del reloj', kind: 'voice' as const },
  { quoteId: 'mus1', title: 'Música elegante', kind: 'music' as const },
];

afterEach(() => vi.restoreAllMocks());

describe('Proyecto en Estudio (pasos 6 y 7)', () => {
  it('enseña cabecera, vista previa y escenas, y Alargar añade una pieza lista al final', async () => {
    vi.spyOn(projects, 'getEstudioProject').mockResolvedValue(project([scene(1), scene(2)]));
    const extend = vi.spyOn(projects, 'extendEstudioProject').mockResolvedValue(project([scene(1), scene(2), scene(3)]));
    render(<EstudioProjectStage projectId="p1" pieces={pieces} />);
    expect(await screen.findByRole('heading', { name: 'Anuncio del reloj' })).toBeInTheDocument();
    expect(screen.getByText('Proyecto · 2 escenas · 16 s · 16:9 · 720p')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /1 · Plano 1/ })).toHaveAttribute('aria-current', 'true');
    fireEvent.click(screen.getByRole('button', { name: /Alargar/ }));
    // Solo vídeos e imágenes: la voz y la música no alargan.
    expect(screen.queryByText('Locución del reloj')).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'Añadir' }));
    await waitFor(() => expect(extend).toHaveBeenCalledWith('p1', 'v9', 'Reloj girando'));
    expect(await screen.findByRole('button', { name: /3 · Plano 3/ })).toBeInTheDocument();
  });

  it('Recortar guarda el tramo de la escena elegida y se puede quitar', async () => {
    vi.spyOn(projects, 'getEstudioProject').mockResolvedValue(project([scene(1), scene(2)]));
    const trim = vi.spyOn(projects, 'trimEstudioScene').mockResolvedValue(project([scene(1), scene(2, { trim: { inSec: 1.5, outSec: 6 } })]));
    render(<EstudioProjectStage projectId="p1" pieces={pieces} />);
    fireEvent.click(await screen.findByRole('button', { name: /2 · Plano 2/ }));
    fireEvent.click(screen.getByRole('button', { name: /Recortar/ }));
    fireEvent.change(screen.getByLabelText('Inicio (s)'), { target: { value: '1.5' } });
    fireEvent.change(screen.getByLabelText('Fin (s)'), { target: { value: '6' } });
    fireEvent.click(screen.getByRole('button', { name: 'Guardar recorte (4,5 s)' }));
    await waitFor(() => expect(trim).toHaveBeenCalledWith('p1', 's2', { inSec: 1.5, outSec: 6 }));
    expect(await screen.findByText('4,5 s · recortada')).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText('Fin (s)'), { target: { value: '1.7' } });
    expect(screen.getByRole('button', { name: /Guardar recorte/ })).toBeDisabled();
  });

  it('Voz y música elige una de cada entre las listas', async () => {
    vi.spyOn(projects, 'getEstudioProject').mockResolvedValue(project([scene(1)]));
    const audio = vi.spyOn(projects, 'setEstudioProjectAudio').mockResolvedValue(project([scene(1)], { voiceQuoteId: 'voz1' }));
    render(<EstudioProjectStage projectId="p1" pieces={pieces} />);
    fireEvent.click(await screen.findByRole('button', { name: /Voz y música/ }));
    fireEvent.change(screen.getByLabelText(/Voz en off/), { target: { value: 'voz1' } });
    await waitFor(() => expect(audio).toHaveBeenCalledWith('p1', { voiceQuoteId: 'voz1' }));
  });

  it('Unir exige todas las escenas listas, prepara el montaje y lo arranca', async () => {
    vi.spyOn(projects, 'getEstudioProject').mockResolvedValue(project([scene(1), scene(2, { state: 'creandose', versions: [] })], { state: 'creandose' }));
    render(<EstudioProjectStage projectId="p1" pieces={pieces} />);
    fireEvent.click(await screen.findByRole('button', { name: /Unir$/ }));
    expect(screen.getByText(/Falta 1 escena por crear/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Unir 2 escenas' })).toBeDisabled();
  });

  it('con todo listo, Unir arranca el montaje y lo sigue', async () => {
    const ready = project([scene(1), scene(2)]);
    vi.spyOn(projects, 'getEstudioProject').mockResolvedValue(ready);
    const prepare = vi.spyOn(projects, 'prepareEstudioProjectMontage').mockResolvedValue({ montageId: 'm1', project: { ...ready, montageId: 'm1' } });
    let started!: (value: { state: 'running' }) => void;
    const start = vi.spyOn(montage, 'startMontage').mockReturnValue(new Promise(resolve => { started = resolve; }));
    const status = vi.spyOn(montage.httpEstudioMontageClient, 'status').mockResolvedValue({ state: 'running', step: 'montando' });
    const retryHistory = vi.fn();
    useWorkspaceStore.setState({ activeThreadId: 'chat-1', retryHistory });
    render(<EstudioProjectStage projectId="p1" pieces={pieces} />);
    fireEvent.click(await screen.findByRole('button', { name: /Unir$/ }));
    fireEvent.click(screen.getByRole('button', { name: 'Unir 2 escenas' }));
    await waitFor(() => expect(start).toHaveBeenCalledWith('m1'));
    // 16-12: con la conversación abierta, para que Uony avise allí; el panel Unir se cierra.
    expect(prepare).toHaveBeenCalledWith('p1', 'chat-1');
    // 16-12: mientras arranca, la tarjeta no lee el estado (si no, lo veía «Para montar» y no lo seguía).
    await new Promise(resolve => setTimeout(resolve, 50));
    expect(status).not.toHaveBeenCalled();
    started({ state: 'running' });
    expect(await screen.findByText(/Uony está uniendo tu vídeo/)).toBeInTheDocument();
    expect(retryHistory).toHaveBeenCalled();
    expect(screen.queryByRole('button', { name: 'Unir 2 escenas' })).not.toBeInTheDocument();
  });
});
