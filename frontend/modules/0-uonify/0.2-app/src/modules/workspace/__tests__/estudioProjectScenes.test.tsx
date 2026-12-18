import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import type { EstudioProject, EstudioProjectScene } from '../api/estudioProjects';
import { EstudioProjectScenes } from '../components/views/EstudioProjectScenes';

const scene = (id: string, position: number, state = 'pendiente'): EstudioProjectScene => ({
  id, position, title: `Plano ${position}`, direction: 'Mano y reloj', durationSec: 8, elements: [], trim: null,
  state, stage: null, current: null, versions: [],
});
const project = {
  id: 'p1', title: 'Kheled', productLabel: null, aspect: '16:9', resolution: '720p', sceneCount: 3, durationSec: 24,
  state: 'borrador', progress: { done: 0, total: 3, creatingScene: null }, updatedAt: '2026-12-17T00:00:00Z',
  scenes: [scene('a', 1, 'lista'), scene('b', 2), scene('c', 3)],
} as EstudioProject;

function setup(selectedId = 'b') {
  const props = { onSelect: vi.fn(), onReorder: vi.fn(), onEdit: vi.fn(), onCreate: vi.fn() };
  render(<EstudioProjectScenes project={project} selectedId={selectedId} busy={false} stateOf={s => s.state}
    thumbOf={s => (s.state === 'lista' ? { url: '/api/x/media', kind: 'image' } : null)} {...props} />);
  return props;
}

describe('fila de escenas del proyecto (17-12-2026)', () => {
  it('las flechas cambian el orden y mandan todas las escenas', () => {
    const { onReorder } = setup('b');
    fireEvent.click(screen.getByRole('button', { name: 'Mover antes' }));
    expect(onReorder).toHaveBeenCalledWith(['b', 'a', 'c']);
    fireEvent.click(screen.getByRole('button', { name: 'Mover después' }));
    expect(onReorder).toHaveBeenLastCalledWith(['a', 'c', 'b']);
  });

  it('arrastrar una escena sobre otra la pone en su sitio', () => {
    const { onReorder } = setup();
    const items = screen.getAllByRole('listitem');
    fireEvent.dragStart(items[2], { dataTransfer: { setData: () => undefined, effectAllowed: '' } });
    fireEvent.dragOver(items[0]);
    fireEvent.drop(items[0]);
    expect(onReorder).toHaveBeenCalledWith(['c', 'a', 'b']);
  });

  it('una escena sin crear ofrece «Crear esta escena»; una creada no', () => {
    const { onCreate } = setup('b');
    fireEvent.click(screen.getByRole('button', { name: 'Crear esta escena' }));
    expect(onCreate).toHaveBeenCalledWith(project.scenes[1]);
  });

  it('editar guarda el título y la indicación', () => {
    const { onEdit } = setup('a');
    expect(screen.queryByRole('button', { name: 'Crear esta escena' })).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: /Editar/ }));
    fireEvent.change(screen.getByLabelText('Título de la escena'), { target: { value: 'El porte' } });
    fireEvent.click(screen.getByRole('button', { name: 'Guardar' }));
    expect(onEdit).toHaveBeenCalledWith('a', { title: 'El porte', direction: 'Mano y reloj' });
  });
});
