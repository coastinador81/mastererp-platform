import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import type { ClipQuoteJob, EstudioClipClient } from '../api/estudioClip';
import { EstudioView } from '../components/views/EstudioView';
import { resetWorkspaceStore, useWorkspaceStore } from '../hooks/workspaceStore';
import type { EstudioCard } from '../model/estudioCard';
import { estudioLibraryEntries, estudioMatches, estudioVideoDetail } from '../model/estudioLibrary';
import type { Thread } from '../model/workspaceState';

// Pantalla del Estudio, paso 1 (orden del dueño del 04-12-2026): Biblioteca con los vídeos ya pedidos a Uony y el
// elegido en el centro. Solo lee: ninguna prueba puede llegar a autorizar ni confirmar (eso es el «Crear» del chat).
vi.mock('@/shared/api/config', () => ({ USE_MOCKS: false, API_BASE: '/api' }));
vi.mock('@/modules/auth', () => ({ currentAccountEmail: () => 'seller@example.test',
  useSession: () => ({ status: 'ready', user: { email: 'seller@example.test' } }) }));

const Q1 = '3f1d2c4b-5a6e-4f70-8a9b-0c1d2e3f4a5b';
const Q2 = '7c6b5a49-3827-4165-8a43-2b1c0d9e8f7a';
const Q3 = '1a2b3c4d-5e6f-4a70-8b9c-0d1e2f3a4b5c';
const JOB = '9a8b7c6d-5e4f-4a3b-8c2d-1e0f9a8b7c6d';
const FILE = 'drive-file-0123456789';

const plan = (thread: string, quoteId: string, title: string, aspect = '16:9'): EstudioCard => ({ kind: 'plan',
  threadId: `estudio-clip:${thread}`, title,
  meta: { format: 'Vídeo rápido', scenes: 1, durationSec: 8, aspect, resolution: '720p', engineLabel: 'Vídeo con IA de Google' },
  scenes: [{ index: 1, title }], maxEur: '0.82', payer: 'customer_google_project', quoteId });

const thread = (id: string, cards: EstudioCard[]): Thread => ({ id, title: 'Vídeo', service: null, view: 'default',
  messages: cards.map((card, index) => ({ role: 'assistant' as const, text: `Propuesta ${index}`, estudioCard: card })) });

function fakeClient(jobs: Record<string, ClipQuoteJob['status']>) {
  const forbidden = vi.fn(() => { throw new Error('La pantalla del Estudio no puede crear ni cobrar'); });
  const client = {
    quote: forbidden, authorize: forbidden, confirm: forbidden, status: forbidden, latest: forbidden,
    quoteJob: vi.fn(async (_thread: string, quoteId: string) => (jobs[quoteId] === 'quoted'
      ? { quoteId, status: 'quoted' } : { quoteId, status: jobs[quoteId], jobId: JOB }) as ClipQuoteJob),
    preview: vi.fn(async () => ({ fileId: FILE })),
  } as unknown as EstudioClipClient;
  return { client, forbidden };
}

function mount(client: EstudioClipClient) {
  // Sin elementos: esta prueba es de los vídeos (los Elementos tienen la suya, estudioElementDialog.test.tsx).
  const elementsClient = { list: vi.fn(async () => []), create: vi.fn(), photo: vi.fn() };
  return render(<MemoryRouter initialEntries={['/espacio/estudio']}><EstudioView client={client} elementsClient={elementsClient} /></MemoryRouter>);
}

beforeEach(() => resetWorkspaceStore());

it('reúne las tarjetas con cotización, sin repetir, de la más reciente a la más antigua', () => {
  const threads = [thread('t1', [plan('t1', Q1, 'Primero'), plan('t1', Q1, 'Primero')]), thread('t2', [plan('t2', Q2, 'Segundo')])];
  expect(estudioLibraryEntries(threads).map(entry => entry.plan.title)).toEqual(['Segundo', 'Primero']);
  expect(estudioLibraryEntries(threads, 1)).toHaveLength(1);
  expect(estudioVideoDetail(plan('t1', Q1, 'A'))).toBe('8 s · 16:9');
  expect(estudioVideoDetail(plan('t1', Q1, 'A'), true)).toBe('8 s · 16:9 · 720p');
  expect(estudioMatches(plan('t1', Q1, 'Atardecer en el Salto Ángel'), 'salto angel')).toBe(true);
  expect(estudioMatches(plan('t1', Q1, 'Atardecer'), '  ')).toBe(true);
  expect(estudioMatches(plan('t1', Q1, 'Atardecer'), 'zapatilla')).toBe(false);
});

it('«Nuevo proyecto» abre una conversación nueva con Uony sin salir del Estudio y la búsqueda filtra por nombre', async () => {
  useWorkspaceStore.setState({ activeThreadId: 't1', threads: [
    thread('t1', [plan('t1', Q1, 'Taza al amanecer')]),
    thread('t2', [plan('t2', Q2, 'Zapatilla girando')]),
  ] });
  const { client, forbidden } = fakeClient({ [Q1]: 'ready', [Q2]: 'ready' });
  mount(client);
  const library = screen.getByRole('complementary', { name: 'Biblioteca' });
  await waitFor(() => expect(within(library).getByText('2 piezas')).toBeInTheDocument());
  const user = userEvent.setup();
  await user.type(within(library).getByRole('searchbox', { name: 'Buscar en la Biblioteca' }), 'zapatilla');
  expect(within(library).queryByText('Taza al amanecer')).not.toBeInTheDocument();
  expect(within(library).getByText('Zapatilla girando')).toBeInTheDocument();
  // El contador cuenta todos los vídeos, no solo los que coinciden.
  expect(within(library).getByText('2 piezas')).toBeInTheDocument();
  await user.clear(within(library).getByRole('searchbox', { name: 'Buscar en la Biblioteca' }));
  await user.type(within(library).getByRole('searchbox', { name: 'Buscar en la Biblioteca' }), 'bicicleta');
  expect(within(library).getByText('Ninguna pieza se llama así.')).toBeInTheDocument();
  await user.click(within(library).getByRole('button', { name: 'Nuevo proyecto' }));
  expect(useWorkspaceStore.getState().activeThreadId).toBeNull();
  expect(forbidden).not.toHaveBeenCalled();
});

it('enseña los vídeos creados, abre el más reciente listo y no pinta los que siguen sin crear', async () => {
  useWorkspaceStore.setState({ threads: [
    thread('t1', [plan('t1', Q1, 'Taza al amanecer')]),
    thread('t2', [plan('t2', Q2, 'Zapatilla girando')]),
    thread('t3', [plan('t3', Q3, 'Sin crear todavía')]),
  ] });
  const { client, forbidden } = fakeClient({ [Q1]: 'ready', [Q2]: 'queued', [Q3]: 'quoted' });
  mount(client);
  const library = screen.getByRole('complementary', { name: 'Biblioteca' });
  await waitFor(() => expect(within(library).getByText('2 piezas')).toBeInTheDocument());
  expect(within(library).queryByText('Sin crear todavía')).not.toBeInTheDocument();
  expect(within(library).getByText('Creándose', { exact: false })).toBeInTheDocument();
  // Al entrar se ve el terminado (no el más reciente, que aún se está creando).
  expect(await screen.findByRole('heading', { level: 2, name: 'Taza al amanecer' })).toBeInTheDocument();
  const user = userEvent.setup();
  await user.click(screen.getByRole('button', { name: 'Reproducir «Taza al amanecer»' }));
  expect(document.querySelector('iframe')?.getAttribute('src')).toContain(FILE);
  await user.click(within(library).getByRole('button', { name: /^Zapatilla girando/ }));
  expect(screen.getByRole('heading', { level: 2, name: 'Zapatilla girando' })).toBeInTheDocument();
  expect(within(library).getByRole('button', { name: /^Zapatilla girando/ })).toHaveAttribute('aria-current', 'true');
  // Boceto v3: lo que se está creando sale arriba con su avance.
  expect(within(library).getByRole('button', { name: /^Creando/ })).toHaveTextContent('Zapatilla girando · te aviso al terminar');
  expect(forbidden).not.toHaveBeenCalled();
});

it('sin vídeos, invita a pedírselo a Uony en el chat', async () => {
  useWorkspaceStore.setState({ threads: [thread('t1', [plan('t1', Q1, 'Sin crear')])] });
  const { client } = fakeClient({ [Q1]: 'quoted' });
  mount(client);
  expect(await screen.findByRole('heading', { name: 'Aquí verás tus piezas' })).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Pedírselo a Uony' })).toBeInTheDocument();
  expect(screen.getByText('0 piezas')).toBeInTheDocument();
  // Sin vídeos no hay nada que buscar.
  expect(screen.queryByRole('searchbox')).not.toBeInTheDocument();
});

it('boceto v3: el filtro sin piezas dice qué falta, la pieza atascada no promete aviso y la Biblioteca se pliega', async () => {
  useWorkspaceStore.setState({ threads: [
    thread('t1', [plan('t1', Q1, 'Taza al amanecer')]),
    thread('t2', [plan('t2', Q2, 'Reloj atascado')]),
  ] });
  const { client } = fakeClient({ [Q1]: 'ready', [Q2]: 'stalled' });
  mount(client);
  const library = screen.getByRole('complementary', { name: 'Biblioteca' });
  await waitFor(() => expect(within(library).getByText('2 piezas')).toBeInTheDocument());
  // Atascada: sale en la lista como «No terminó» y nunca en la tarjeta «Creando».
  expect(within(library).getByText('No terminó', { exact: false })).toBeInTheDocument();
  expect(within(library).queryByRole('button', { name: /^Creando/ })).not.toBeInTheDocument();
  const user = userEvent.setup();
  await user.selectOptions(within(library).getByRole('combobox', { name: 'Filtros' }), 'audio');
  expect(screen.getByRole('heading', { level: 2, name: 'Aún no tienes voz ni música.' })).toBeInTheDocument();
  expect(screen.queryByText('Aquí verás tus piezas')).not.toBeInTheDocument();
  await user.click(within(library).getByRole('button', { name: 'Ocultar la Biblioteca' }));
  expect(screen.queryByRole('complementary', { name: 'Biblioteca' })).not.toBeInTheDocument();
  await user.click(screen.getByRole('button', { name: 'Mostrar la Biblioteca' }));
  expect(screen.getByRole('complementary', { name: 'Biblioteca' })).toBeInTheDocument();
});
