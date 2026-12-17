import type { ReactNode } from 'react';
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router';
import { api } from '@/shared/api/client';
import { CHAT_CLIP_DRIVE_NOTE } from '../components/ConversationClipCard';
import { ConversationMessages } from '../components/ConversationMessages';
import { ensureDurablePrompt, settleDurableRequest, showDurablePending } from '../hooks/durableDelivery';
import { useGooglePreferences } from '../hooks/googlePreferences';
import { sendLivePrompt, useLiveHistory } from '../hooks/liveConversation';
import { setUi } from '../hooks/uiStore';
import { resetWorkspaceStore, useWorkspaceStore } from '../hooks/workspaceStore';
import type { EstudioCard } from '../model/estudioCard';

// La tarjeta «Para crear» llega con el turno (escrito, respuesta directa o historial) y su «Crear» usa las rutas del
// motor 090 del hilo dedicado. Red interna: la prueba del dueño es por la interfaz real (dev.uonify.com).
vi.mock('@/shared/api/config', () => ({ USE_MOCKS: false, API_BASE: '/api' }));
vi.mock('@/modules/auth', () => ({ currentAccountEmail: () => 'seller@example.test',
  useSession: () => ({ status: 'ready', user: { email: 'seller@example.test' } }) }));

const ACCOUNT = 'seller@example.test';
const THREAD = 'thread-1733000000000-ab12';
const QUOTE = '3f1d2c4b-5a6e-4f70-8a9b-0c1d2e3f4a5b';
const QUOTE_2 = '7c6b5a49-3827-4165-8a43-2b1c0d9e8f7a';
const JOB = '9a8b7c6d-5e4f-4a3b-8c2d-1e0f9a8b7c6d';
const SHA = 'b'.repeat(64);
const FILE = 'drive-file-0123456789';
const BASE = '/uony/threads/estudio-clip%3Athread-1733000000000-ab12/creative-clips';
const REPLY = 'Te propongo este vídeo: Una taza de café humea junto a la ventana mientras sale el sol. Es un vídeo rápido de 8 s, en horizontal (16:9) y con sonido. Como máximo cuesta ≈ 0,82 € y lo paga tu proyecto de Google. Si te encaja, pulsa «Crear» en la tarjeta; si quieres cambiar algo, dímelo.';
// Lo que escribe el servidor (creative_text_video_tool.server_reply) cuando no puede poner precio a la tarjeta.
const NO_PRICE_REPLY = 'Te propongo este vídeo: Una taza de café humea junto a la ventana al atardecer. Es un vídeo rápido de 8 s, en horizontal (16:9) y con sonido. Todavía no puedo darte su precio y, sin precio, no se puede crear. Pídemelo de nuevo en un rato.';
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

function History() { useLiveHistory(); return null; }

function mount(history: ReactNode = null) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={client}><MemoryRouter initialEntries={['/espacio']}>
    {history}<ConversationMessages centredInService={false} />
  </MemoryRouter></QueryClientProvider>);
}

function deliver(estudioCard: unknown) {
  const epoch = useWorkspaceStore.getState().historyEpoch;
  act(() => settleDurableRequest(ACCOUNT, epoch, { requestId: 'r1', threadId: THREAD, status: 'success',
    response: { reply: REPLY, model: 'gemini-3.5-flash', effort: 'medium', estudioCard } }));
}

/** Otro turno escrito por la vía real: el mensaje del cliente, la espera y la respuesta de Uony. */
function turn(requestId: string, text: string, reply: string, estudioCard?: unknown) {
  const epoch = useWorkspaceStore.getState().historyEpoch;
  act(() => {
    ensureDurablePrompt(ACCOUNT, epoch, requestId, THREAD, text, 'auto', 'medium');
    showDurablePending(ACCOUNT, epoch, requestId, THREAD);
  });
  act(() => settleDurableRequest(ACCOUNT, epoch, { requestId, threadId: THREAD, status: 'success',
    response: { reply, model: 'gemini-3.5-flash', effort: 'medium', estudioCard } }));
}

/** Las rutas del motor 090 de este hilo (cada cotización, en quoted hasta que su «Crear» la autoriza; después, en
 *  `after`), la entrega a Drive y las del chat que pida la prueba (`chat`: respuesta por ruta, de GET o de POST). */
function clipRoutes(chat: Record<string, unknown> = {}, after: 'queued' | 'ready' = 'queued') {
  const authorized = new Set<string>();
  const get = vi.spyOn(api, 'get').mockImplementation(async (route: string) => {
    if (Object.hasOwn(chat, route)) return chat[route];
    const quoteId = [QUOTE, QUOTE_2].find(id => route === `${BASE}/quotes/${id}/job`);
    if (!quoteId) throw new Error(`GET inesperado: ${route}`);
    return authorized.has(quoteId) ? { quoteId, status: after, jobId: JOB } : { quoteId, status: 'quoted' };
  });
  const post = vi.spyOn(api, 'post').mockImplementation(async (route: string) => {
    if (Object.hasOwn(chat, route)) return chat[route];
    const quoteId = [QUOTE, QUOTE_2].find(id => route === `${BASE}/quotes/${id}/authorize`);
    if (quoteId) { authorized.add(quoteId); return { jobId: JOB, requestSha256: SHA, status: 'queued' }; }
    if (route === `${BASE}/confirmations`) return { status: 'confirmed' };
    if (route === `/uony/estudio/clips/${JOB}/preview`) return { fileId: FILE };
    throw new Error(`POST inesperado: ${route}`);
  });
  const routes = (calls: unknown[][]) => calls.map(([route]) => String(route));
  const clipPosts = () => routes(post.mock.calls).filter(route => route.includes('/creative-clips'));
  return { get, post, routes, clipPosts };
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

it('un «Sí, créalo» sin aprobación de Uony en la respuesta no crea nada: la tarjeta sigue con su precio y su «Crear», y solo el clic autoriza y confirma', async () => {
  const { clipPosts } = clipRoutes();
  mount();
  deliver(card());
  await waitFor(() => expect(screen.getByRole('button', { name: 'Crear' })).toBeEnabled());
  // El cliente contesta por escrito y Uony responde sin tarjeta nueva, recordándole que pulse «Crear».
  turn('r2', 'Sí, créalo', YES_REPLY);
  expect(screen.getByText(YES_REPLY)).toBeInTheDocument();
  const plan = screen.getByRole('region', { name: 'Plan del Estudio: Taza humeante al amanecer' });
  expect(plan).toHaveTextContent('Como máximo ≈ 0,82 €');
  // Decisión del dueño (02-12-2026, opción (a) de H1): la tarjeta de vídeo más reciente conserva «Crear».
  expect(within(plan).getByRole('button', { name: 'Crear' })).toBeEnabled();
  // Un «sí» escrito nunca abre la puerta del dinero: ni authorize ni confirmations hasta el clic.
  expect(clipPosts()).toEqual([]);
  fireEvent.click(within(plan).getByRole('button', { name: 'Crear' }));
  expect(await screen.findByRole('region', { name: 'Creando: Taza humeante al amanecer' })).toBeInTheDocument();
  expect(clipPosts()).toEqual([`${BASE}/quotes/${QUOTE}/authorize`, `${BASE}/confirmations`]);
});

it('17-12-2026: si el cliente aprueba el precio en el chat, la tarjeta se crea sola, con la misma ruta que «Crear»', async () => {
  const { clipPosts } = clipRoutes();
  mount();
  deliver(card());
  await waitFor(() => expect(screen.getByRole('button', { name: 'Crear' })).toBeEnabled());
  // Uony reconoce el «sí» y la respuesta del turno trae la aprobación de esa cotización.
  const epoch = useWorkspaceStore.getState().historyEpoch;
  act(() => {
    ensureDurablePrompt(ACCOUNT, epoch, 'r2', THREAD, 'Sí, adelante', 'auto', 'medium');
    showDurablePending(ACCOUNT, epoch, 'r2', THREAD);
  });
  act(() => settleDurableRequest(ACCOUNT, epoch, { requestId: 'r2', threadId: THREAD, status: 'success',
    response: { reply: 'Perfecto, la pongo en marcha.', model: 'gemini-3.5-flash', effort: 'medium',
      estudioApproval: { quoteIds: [QUOTE] } } }));
  expect(await screen.findByRole('region', { name: 'Creando: Taza humeante al amanecer' })).toBeInTheDocument();
  expect(clipPosts()).toEqual([`${BASE}/quotes/${QUOTE}/authorize`, `${BASE}/confirmations`]);
});

it('con dos tarjetas de vídeo en el hilo, solo la más reciente tiene «Crear», aunque el cliente escriba después', async () => {
  const { clipPosts } = clipRoutes();
  mount();
  deliver(card());
  turn('r2', 'Mejor al atardecer', 'Te propongo este otro vídeo.', card({ title: 'Taza humeante al atardecer', quoteId: QUOTE_2 }));
  turn('r3', 'Sí, créalo', YES_REPLY);
  const older = screen.getByRole('region', { name: 'Plan del Estudio: Taza humeante al amanecer' });
  const latest = screen.getByRole('region', { name: 'Plan del Estudio: Taza humeante al atardecer' });
  await waitFor(() => expect(within(latest).getByRole('button', { name: 'Crear' })).toBeEnabled());
  expect(within(latest).getByRole('button', { name: 'Cambiar' })).toBeEnabled();
  // La anterior conserva su precio, sin «Crear» ni «Cambiar».
  expect(older).toHaveTextContent('Como máximo ≈ 0,82 €');
  expect(within(older).queryByRole('button', { name: 'Crear' })).not.toBeInTheDocument();
  expect(within(older).queryByRole('button', { name: 'Cambiar' })).not.toBeInTheDocument();
  expect(screen.getAllByRole('button', { name: 'Crear' })).toHaveLength(1);
  expect(clipPosts()).toEqual([]);
});

// La más reciente es la última «Para crear» del hilo, tenga precio o no: si no, el único «Crear» que crea sería el de la
// versión que el cliente pidió cambiar (dueño, 02-12-2026: las anteriores, con su precio y sin «Crear»).
const noPrice = () => card({ title: 'Taza humeante al atardecer', maxEur: null, quoteId: null });

it('si la tarjeta de vídeo más reciente llega sin precio, la anterior se queda con su precio y sin «Crear», también tras un «sí»', async () => {
  const { get, clipPosts } = clipRoutes();
  mount();
  deliver(card());
  await waitFor(() => expect(screen.getByRole('button', { name: 'Crear' })).toBeEnabled());
  turn('r2', 'Mejor al atardecer', NO_PRICE_REPLY, noPrice());
  const older = screen.getByRole('region', { name: 'Plan del Estudio: Taza humeante al amanecer' });
  const latest = screen.getByRole('region', { name: 'Plan del Estudio: Taza humeante al atardecer' });
  expect(older).toHaveTextContent('Como máximo ≈ 0,82 €');
  expect(within(older).queryByRole('button', { name: 'Crear' })).not.toBeInTheDocument();
  expect(within(older).queryByRole('button', { name: 'Cambiar' })).not.toBeInTheDocument();
  expect(latest).toHaveTextContent('Te digo el precio exacto antes de empezar.');
  // Un solo «Crear», el de la tarjeta sin precio, desactivado y sin llamar a nada.
  expect(screen.getAllByRole('button', { name: 'Crear' })).toEqual([within(latest).getByRole('button', { name: 'Crear' })]);
  expect(within(latest).getByRole('button', { name: 'Crear' })).toBeDisabled();
  turn('r3', 'Sí, créalo', YES_REPLY);
  expect(screen.queryAllByRole('button', { name: 'Crear' })).toEqual([]);
  // Solo se lee la cotización de la anterior; la sin precio no llama a nada, y nada autoriza ni confirma.
  expect(new Set(get.mock.calls.map(([route]) => String(route)).filter(route => route.includes('/creative-clips'))))
    .toEqual(new Set([`${BASE}/quotes/${QUOTE}/job`]));
  expect(clipPosts()).toEqual([]);
});

it('al recargar, tras una tarjeta de vídeo sin precio, la anterior tampoco tiene «Crear»', async () => {
  resetWorkspaceStore();
  setUi({ pendingReply: null, provisionalReply: null });
  const { get, clipPosts } = clipRoutes({ '/uony/threads': { threads: [{ id: THREAD, title: 'Vídeo',
    service: null, view: 'default', messages: [
      { role: 'user', text: 'Hazme un vídeo de una taza de café al amanecer', requestId: 'r1' },
      { role: 'assistant', text: REPLY, requestId: 'r1', model: 'gemini-3.5-flash', estudioCard: card() },
      { role: 'user', text: 'Mejor al atardecer', requestId: 'r2' },
      { role: 'assistant', text: NO_PRICE_REPLY, requestId: 'r2', model: 'gemini-3.5-flash', estudioCard: noPrice() },
    ] }] } });
  mount(<History />);
  const older = await screen.findByRole('region', { name: 'Plan del Estudio: Taza humeante al amanecer' });
  await waitFor(() => expect(get).toHaveBeenCalledWith(`${BASE}/quotes/${QUOTE}/job`, { signal: expect.any(AbortSignal) }));
  expect(older).toHaveTextContent('Como máximo ≈ 0,82 €');
  expect(within(older).queryByRole('button', { name: 'Crear' })).not.toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Crear' })).toBeDisabled(); // el de la tarjeta sin precio
  expect(clipPosts()).toEqual([]);
});

it('tras crear el vídeo, si el cliente escribe después, la tarjeta del vídeo terminado deja sus acciones al último mensaje', async () => {
  // Solo «Crear» se queda aunque el cliente escriba después (dueño, 02-12-2026); el resto, como en el resto del Estudio.
  clipRoutes({}, 'ready');
  mount();
  deliver(card());
  await waitFor(() => expect(screen.getByRole('button', { name: 'Crear' })).toBeEnabled());
  fireEvent.click(screen.getByRole('button', { name: 'Crear' }));
  const name = 'Resultado: Taza humeante al amanecer';
  expect(within(await screen.findByRole('region', { name })).getByRole('button', { name: 'Descargar' })).toBeEnabled();
  turn('r2', 'Gracias', 'De nada.');
  const result = screen.getByRole('region', { name });
  expect(within(result).getByRole('button', { name: 'Reproducir el vídeo aquí' })).toBeEnabled();
  expect(within(result).getByText(CHAT_CLIP_DRIVE_NOTE)).toBeInTheDocument();
  expect(within(result).queryByRole('button', { name: 'Descargar' })).not.toBeInTheDocument();
  expect(within(result).queryByRole('button', { name: 'Cambiar una escena' })).not.toBeInTheDocument();
});

it('al recargar, la tarjeta vuelve con el historial, lee su estado por la cotización y, con quoted, ofrece «Crear»', async () => {
  resetWorkspaceStore();
  setUi({ pendingReply: null, provisionalReply: null });
  // El historial guarda la tarjeta con su turno; aquí, con un «sí» escrito después.
  const { get, routes, clipPosts } = clipRoutes({ '/uony/threads': { threads: [{ id: THREAD, title: 'Vídeo',
    service: null, view: 'default', messages: [
      { role: 'user', text: 'Hazme un vídeo de una taza de café al amanecer', requestId: 'r1' },
      { role: 'assistant', text: REPLY, requestId: 'r1', model: 'gemini-3.5-flash', estudioCard: card() },
      { role: 'user', text: 'Sí, créalo', requestId: 'r2' },
      { role: 'assistant', text: YES_REPLY, requestId: 'r2', model: 'gemini-3.5-flash' },
    ] }] } });
  mount(<History />);
  const plan = await screen.findByRole('region', { name: 'Plan del Estudio: Taza humeante al amanecer' });
  await waitFor(() => expect(within(plan).getByRole('button', { name: 'Crear' })).toBeEnabled());
  expect(routes(get.mock.calls).filter(route => route === '/uony/threads' || route.includes('/creative-clips')))
    .toEqual(['/uony/threads', `${BASE}/quotes/${QUOTE}/job`]);
  expect(plan).toHaveTextContent('Como máximo ≈ 0,82 €');
  expect(clipPosts()).toEqual([]);
});

it('con la respuesta directa (sin trabajo duradero), la tarjeta llega con el turno y lee su estado por la cotización', async () => {
  setUi({ pendingReply: null, provisionalReply: null });
  useWorkspaceStore.setState({ threads: [{ id: THREAD, title: 'Vídeo', service: null, view: 'default', messages: [] }] });
  useGooglePreferences.setState({ account: ACCOUNT, saving: false,
    data: { models: [], efforts: [], preferences: { model: 'auto', effort: 'medium' }, autoPolicy: '' } });
  const { get, post, routes, clipPosts } = clipRoutes({ '/uony/messages': { reply: REPLY, model: 'gemini-3.5-flash',
    effort: 'medium', estudioCard: card() } });
  mount();
  act(() => { expect(sendLivePrompt('Hazme un vídeo de una taza de café al amanecer')).toBe(true); });
  const plan = await screen.findByRole('region', { name: 'Plan del Estudio: Taza humeante al amanecer' });
  await waitFor(() => expect(within(plan).getByRole('button', { name: 'Crear' })).toBeEnabled());
  expect(screen.getByText(REPLY)).toBeInTheDocument();
  expect(get).toHaveBeenCalledWith(`${BASE}/quotes/${QUOTE}/job`, { signal: expect.any(AbortSignal) });
  expect(routes(post.mock.calls).filter(route => route === '/uony/messages')).toHaveLength(1);
  expect(clipPosts()).toEqual([]);
  expect(useWorkspaceStore.getState().threads[0].messages.at(-1)?.estudioCard).toMatchObject({ quoteId: QUOTE });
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
