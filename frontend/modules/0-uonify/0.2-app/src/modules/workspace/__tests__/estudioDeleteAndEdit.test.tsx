import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { ApiError } from '@/shared/api/client';
import type { EstudioElement, EstudioElementsClient } from '../api/estudioElements';
import { EstudioElementViewer } from '../components/views/EstudioElementViewer';
import { EstudioElementsCard } from '../components/views/EstudioElementsCard';
import { EstudioStage } from '../components/views/EstudioStage';
import type { EstudioLibraryEntry } from '../model/estudioLibrary';

// Boceto v3 (11-12-2026): papelera y X en cada pieza; editar y borrar elementos; la foto de cada elemento en la barra.
vi.mock('@/shared/api/config', () => ({ USE_MOCKS: false, API_BASE: '/api', apiUrl: (path: string) => `/api${path}` }));

const RELOJ: EstudioElement = { id: '3f1d2c4b-5a6e-4f70-8a9b-0c1d2e3f4a5b', type: 'product', name: 'Reloj', photoCount: 3 };
const entry = { key: 'q1', quoteId: 'q1', chatThreadId: 't1',
  plan: { kind: 'plan', threadId: 'estudio-clip:t1', title: 'Reloj al atardecer', version: 1, scenes: [], items: [] } } as unknown as EstudioLibraryEntry;

beforeEach(() => {
  URL.createObjectURL = vi.fn(() => 'blob:foto');
  URL.revokeObjectURL = vi.fn();
});

function client(overrides: Partial<EstudioElementsClient> = {}): EstudioElementsClient {
  return { list: vi.fn(async () => [RELOJ]), create: vi.fn(), photo: vi.fn(async () => new Blob(['x'])),
    update: vi.fn(async (_id, change) => ({ ...RELOJ, ...change })), remove: vi.fn(async () => undefined), ...overrides };
}

it('la papelera pide confirmación y solo entonces borra la pieza', async () => {
  const onDelete = vi.fn(async () => undefined);
  render(<EstudioStage entry={entry} onDelete={onDelete} onClose={vi.fn()} />);
  await userEvent.click(screen.getByRole('button', { name: 'Borrar esta pieza' }));
  expect(onDelete).not.toHaveBeenCalled();
  const confirm = screen.getByRole('alertdialog');
  expect(confirm).toHaveTextContent('Se quita de tu Biblioteca y de tu Google Cloud');
  await userEvent.click(within(confirm).getByRole('button', { name: 'Borrar' }));
  expect(onDelete).toHaveBeenCalledTimes(1);
});

it('si la pieza aún se está creando, lo dice y no la quita', async () => {
  const onDelete = vi.fn(async () => { throw new ApiError(409, { error: 'piece_busy' }); });
  render(<EstudioStage entry={entry} onDelete={onDelete} />);
  await userEvent.click(screen.getByRole('button', { name: 'Borrar esta pieza' }));
  await userEvent.click(within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Borrar' }));
  expect(await screen.findByRole('alert')).toHaveTextContent('Podrás borrarla cuando termine');
});

it('la X cierra la pieza', async () => {
  const onClose = vi.fn();
  render(<EstudioStage entry={entry} onClose={onClose} />);
  await userEvent.click(screen.getByRole('button', { name: 'Cerrar esta pieza' }));
  expect(onClose).toHaveBeenCalled();
});

it('un elemento se renombra y cambia de tipo desde su ficha', async () => {
  const elements = client();
  const onChanged = vi.fn();
  render(<EstudioElementViewer element={RELOJ} client={elements} onClose={vi.fn()} onChanged={onChanged} />);
  await userEvent.click(screen.getByRole('button', { name: 'Editar' }));
  const name = screen.getByRole('textbox', { name: 'Nombre' });
  await userEvent.clear(name);
  await userEvent.type(name, 'Kheled');
  await userEvent.click(screen.getByRole('button', { name: 'Personaje' }));
  await userEvent.click(screen.getByRole('button', { name: 'Guardar cambios' }));
  await waitFor(() => expect(onChanged).toHaveBeenCalled());
  expect(elements.update).toHaveBeenCalledWith(RELOJ.id, { name: 'Kheled', type: 'character', voice: null });
});

it('un personaje elige su voz y la ficha la enseña; un producto no tiene voz', async () => {
  const elements = client();
  const onChanged = vi.fn();
  const ana: EstudioElement = { ...RELOJ, type: 'character', name: 'Ana', voice: 'Kore' };
  const { unmount } = render(<EstudioElementViewer element={ana} client={elements} onClose={vi.fn()} onChanged={onChanged} />);
  expect(screen.getByText(/Voz de mujer, cálida/)).toBeInTheDocument();
  await userEvent.click(screen.getByRole('button', { name: 'Editar' }));
  await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Voz' }), 'Charon');
  await userEvent.click(screen.getByRole('button', { name: 'Guardar cambios' }));
  await waitFor(() => expect(onChanged).toHaveBeenCalled());
  expect(elements.update).toHaveBeenCalledWith(ana.id, { name: 'Ana', type: 'character', voice: 'Charon' });
  unmount();
  render(<EstudioElementViewer element={RELOJ} client={client()} onClose={vi.fn()} />);
  await userEvent.click(screen.getByRole('button', { name: 'Editar' }));
  expect(screen.queryByRole('combobox', { name: 'Voz' })).toBeNull();
});

it('un elemento se borra tras confirmarlo y la ficha se cierra', async () => {
  const elements = client();
  const onClose = vi.fn();
  render(<EstudioElementViewer element={RELOJ} client={elements} onClose={onClose} onChanged={vi.fn()} />);
  await userEvent.click(screen.getByRole('button', { name: 'Borrar' }));
  expect(elements.remove).not.toHaveBeenCalled();
  expect(screen.getByText(/Las piezas que ya creaste con él no cambian/)).toBeInTheDocument();
  await userEvent.click(screen.getByRole('button', { name: 'Borrar' }));
  await waitFor(() => expect(onClose).toHaveBeenCalled());
  expect(elements.remove).toHaveBeenCalledWith(RELOJ.id);
});

it('la barra de Elementos enseña la foto de cada elemento', () => {
  const { container } = render(
    <MemoryRouter><EstudioElementsCard state={{ elements: [RELOJ], loading: false, failed: false, reload: vi.fn() } as never} onNew={vi.fn()} /></MemoryRouter>);
  expect(container.querySelector('.estudio-element-chip img')).toHaveAttribute('src', `/api/uony/estudio/elements/${RELOJ.id}/photos/0?variant=thumb`);
});
