import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router';
import { api } from '@/shared/api/client';
import { ConversationMessages } from '../components/ConversationMessages';
import { ensureDurablePrompt, settleDurableRequest, showDurablePending } from '../hooks/durableDelivery';
import { setUi } from '../hooks/uiStore';
import { resetWorkspaceStore, useWorkspaceStore } from '../hooks/workspaceStore';
import type { EstudioCard } from '../model/estudioCard';

// La tarjeta «Para crear» llega con el turno escrito y su «Crear» usa las rutas del motor 090 del hilo dedicado.
// Red interna: la prueba del dueño es por la interfaz real (dev.uonify.com).
vi.mock('@/shared/api/config', () => ({ USE_MOCKS: false, API_BASE: '/api' }));
vi.mock('@/modules/auth', () => ({ currentAccountEmail: () => 'seller@example.test',
  useSession: () => ({ status: 'ready', user: { email: 'seller@example.test' } }) }));

const ACCOUNT = 'seller@example.test';
const THREAD = 'thread-1733000000000-ab12';
const QUOTE = '3f1d2c4b-5a6e-4f70-8a9b-0c1d2e3f4a5b';
const JOB = '9a8b7c6d-5e4f-4a3b-8c2d-1e0f9a8b7c6d';
const SHA = 'b'.repeat(64);
const BASE = '/uony/threads/estudio-clip%3Athread-1733000000000-ab12/creative-clips';
const REPLY = 'Te propongo este vídeo: Una taza de café humea junto a la ventana mientras sale el sol. Es un vídeo rápido de 8 s, en horizontal (16:9) y con sonido. Como máximo cuesta ≈ 0,82 € y lo paga tu proyecto de Google. Si te encaja, pulsa «Crear» en la tarjeta; si quieres cambiar algo, dímelo.';
// Lo que el texto base de Uony (uony_provider.py) le pide contestar hoy si el cliente le pide en el chat que lo cree.
const YES_REPLY = 'Para crearlo, pulsa «Crear» en la tarjeta.';
interface FsLike {
  readdirSync(path: string): string[];
  statSync(path: string): { isDirectory(): boolean };
  readFileSync(path: string, encoding: 'utf8'): string;
}
// node:fs sin tipos de Node en la app (las pruebas corren en Node desde la raíz de 0.2-app), como sampleProduct.test.ts.
const loadFs = (): Promise<FsLike> => import(/* @vite-ignore */ `node:${'fs'}`) as Promise<FsLike>;
const cwd = (globalThis as unknown as { process: { cwd(): string } }).process.cwd();

const card = (patch: Partial<EstudioCard> = {}): EstudioCard => ({ kind: 'plan', threadId: `estudio-clip:${THREAD}`,
  title: 'Taza humeante al amanecer',
  meta: { format: 'Vídeo rápido', scenes: 1, durationSec: 8, aspect: '16:9', resolution: '720p', engineLabel: 'Vídeo con IA de Google' },
  scenes: [{ index: 1, title: 'Una taza de café humea junto a la ventana mientras sale el sol.' }],
  maxEur: '0.82', payer: 'customer_google_project', quoteId: QUOTE, ...patch });

function mount() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={client}><MemoryRouter initialEntries={['/espacio']}>
    <ConversationMessages centredInService={false} />
  </MemoryRouter></QueryClientProvider>);
}

function deliver(estudioCard: unknown) {
  const epoch = useWorkspaceStore.getState().historyEpoch;
  act(() => settleDurableRequest(ACCOUNT, epoch, { requestId: 'r1', threadId: THREAD, status: 'success',
    response: { reply: REPLY, model: 'gemini-3.5-flash', effort: 'medium', estudioCard } }));
}

beforeEach(() => {
  resetWorkspaceStore();
  useWorkspaceStore.setState({ activeThreadId: THREAD, historyAccount: ACCOUNT, threads: [{ id: THREAD, title: 'Vídeo',
    service: null, view: 'default', messages: [{ role: 'user', text: 'Hazme un vídeo de una taza de café al amanecer', requestId: 'r1' }] }] });
  setUi({ pendingReply: { threadId: THREAD, requestId: 'r1', label: 'Uony está preparando tu respuesta…' }, provisionalReply: null });
});
afterEach(() => vi.restoreAllMocks());

it('la tarjeta llega con el turno y su «Crear» autoriza y confirma en el hilo dedicado, sin nada al chat', async () => {
  let authorized = false;
  const get = vi.spyOn(api, 'get').mockImplementation(async (route: string) => {
    if (route === `${BASE}/quotes/${QUOTE}/job`) return authorized ? { quoteId: QUOTE, status: 'queued', jobId: JOB } : { quoteId: QUOTE, status: 'quoted' };
    throw new Error(`GET inesperado: ${route}`);
  });
  const post = vi.spyOn(api, 'post').mockImplementation(async (route: string) => {
    if (route === `${BASE}/quotes/${QUOTE}/authorize`) { authorized = true; return { jobId: JOB, requestSha256: SHA, status: 'queued' }; }
    if (route === `${BASE}/confirmations`) return { status: 'confirmed' };
    throw new Error(`POST inesperado: ${route}`);
  });
  mount();
  deliver(card());
  expect(screen.getByText(REPLY)).toBeInTheDocument();
  expect(screen.getByRole('region', { name: 'Plan del Estudio: Taza humeante al amanecer' })).not.toHaveTextContent('contesta');
  await waitFor(() => expect(screen.getByRole('button', { name: 'Crear' })).toBeEnabled());
  expect(get).toHaveBeenCalledWith(`${BASE}/quotes/${QUOTE}/job`, { signal: expect.any(AbortSignal) });
  fireEvent.click(screen.getByRole('button', { name: 'Crear' }));
  expect(await screen.findByRole('region', { name: 'Creando: Taza humeante al amanecer' })).toBeInTheDocument();
  // Cuerpo vacío en authorize y, en confirmations, solo jobId y requestSha256 (que nunca se pinta).
  expect(post.mock.calls.map(([route, body]) => [route, body])).toEqual([
    [`${BASE}/quotes/${QUOTE}/authorize`, {}],
    [`${BASE}/confirmations`, { jobId: JOB, requestSha256: SHA }],
  ]);
  expect(document.body.textContent).not.toContain(SHA);
  expect(document.body.textContent).not.toContain(JOB);
  expect(useWorkspaceStore.getState().threads[0].messages.at(-1)?.estudioCard).toMatchObject({ quoteId: QUOTE });
});

it('un «Sí, créalo» escrito tras la tarjeta no autoriza ni confirma nada; hoy la deja sin «Crear» (lo decide el dueño)', async () => {
  vi.spyOn(api, 'get').mockImplementation(async (route: string) => {
    if (route === `${BASE}/quotes/${QUOTE}/job`) return { quoteId: QUOTE, status: 'quoted' };
    throw new Error(`GET inesperado: ${route}`);
  });
  const post = vi.spyOn(api, 'post');
  mount();
  deliver(card());
  await waitFor(() => expect(screen.getByRole('button', { name: 'Crear' })).toBeEnabled());
  // El cliente contesta por escrito y Uony responde como hoy: sin tarjeta nueva y remitiendo a «Crear».
  const epoch = useWorkspaceStore.getState().historyEpoch;
  act(() => {
    ensureDurablePrompt(ACCOUNT, epoch, 'r2', THREAD, 'Sí, créalo', 'auto', 'medium');
    showDurablePending(ACCOUNT, epoch, 'r2', THREAD);
  });
  act(() => settleDurableRequest(ACCOUNT, epoch, { requestId: 'r2', threadId: THREAD, status: 'success',
    response: { reply: YES_REPLY, model: 'gemini-3.5-flash', effort: 'medium' } }));
  expect(screen.getByText(YES_REPLY)).toBeInTheDocument();
  expect(screen.getByRole('region', { name: 'Plan del Estudio: Taza humeante al amanecer' })).toHaveTextContent('Como máximo ≈ 0,82 €');
  // Lo de hoy, no una decisión (README de 0.2-app, «Pendientes»): con la opción (a), aquí seguiría «Crear»; con la (b),
  // Uony prepara otra tarjeta y su «Crear» es el único del hilo. Esta comprobación cambia con la opción que elija el dueño.
  expect(screen.queryByRole('button', { name: 'Crear' })).not.toBeInTheDocument();
  // Con cualquier opción, un «sí» escrito nunca abre la puerta del dinero: ni authorize ni confirmations.
  expect(post.mock.calls.filter(([route]) => String(route).includes('/creative-clips'))).toEqual([]);
});

it('sin precio, de otro hilo o fuera de la guarda: se pinta tal cual o nada, sin «Crear» y sin llamar a nada', () => {
  const get = vi.spyOn(api, 'get');
  const post = vi.spyOn(api, 'post');
  const view = mount();
  deliver(card({ maxEur: null, quoteId: null }));
  expect(screen.getByText('Te digo el precio exacto antes de empezar.')).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Crear' })).toBeDisabled();
  view.unmount();
  resetWorkspaceStore();
  useWorkspaceStore.setState({ activeThreadId: THREAD, historyAccount: ACCOUNT, threads: [{ id: THREAD, title: 'Vídeo',
    service: null, view: 'default', messages: [{ role: 'assistant', text: 'Otro hilo', estudioCard: card({ threadId: 'estudio-clip:otro-hilo' }) }] }] });
  const other = mount();
  expect(screen.getByRole('button', { name: 'Crear' })).toBeDisabled();
  other.unmount();
  resetWorkspaceStore();
  useWorkspaceStore.setState({ activeThreadId: THREAD, historyAccount: ACCOUNT, threads: [{ id: THREAD, title: 'Vídeo',
    service: null, view: 'default', messages: [{ role: 'user', text: 'Hazme un vídeo', requestId: 'r1' }] }] });
  mount();
  deliver({ ...card(), maxEur: '0.80 USD' });
  expect(screen.queryByRole('region', { name: /Plan del Estudio/ })).not.toBeInTheDocument();
  // Las demás tarjetas del chat leen lo suyo; ninguna llamada es del clip.
  const clipCalls = [...get.mock.calls, ...post.mock.calls].filter(([route]) => String(route).includes('/creative-clips'));
  expect(clipCalls).toEqual([]);
});

it('no queda ninguna entrada escondida del Estudio en la web (ni la variable ni el parámetro de URL)', async () => {
  const fs = await loadFs();
  // Se componen aquí para que esta prueba no se encuentre a sí misma.
  const needles = ['VITE_ESTUDIO_' + 'CLIP_WIRING', 'estudio=' + 'clip', 'estudioClip' + 'WiringEnabled'];
  const found: string[] = [];
  let scanned = 0;
  const walk = (dir: string) => {
    for (const name of fs.readdirSync(dir)) {
      const file = `${dir}/${name}`;
      if (fs.statSync(file).isDirectory()) { walk(file); continue; }
      if (!/\.(ts|tsx)$/.test(name)) continue;
      scanned += 1;
      if (needles.some(needle => fs.readFileSync(file, 'utf8').includes(needle))) found.push(file);
    }
  };
  walk(`${cwd}/src`);
  expect(scanned).toBeGreaterThan(500); // ha recorrido de verdad el código de la web
  expect(found).toEqual([]);
});
