import { useLayoutEffect } from 'react';
import { act, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { api, ApiError } from '@/shared/api/client';
import { GoogleCloudConnection } from '../components/GoogleCloudConnection';
import { CONNECTION_READY, type ProjectChecks } from '../model/projectChecks';
import { PROJECT_READY } from '../model/preparation';

// La aceptación tiene sus pruebas en el módulo de cuenta: aquí basta con saber qué recibe y cuándo se acepta.
vi.mock('@/modules/auth', () => ({ currentAccountEmail: () => 'owner@example.test',
  UpdatedTerms: ({ refusal, onAccepted, onTitle }: { refusal?: { data?: { outdated?: { id: string }[] } }; onAccepted: () => void; onTitle?: (title: string) => void }) => {
    useLayoutEffect(() => onTitle?.(refusal?.data?.outdated?.length === 0 ? 'Completa los datos de tu cuenta' : 'Condiciones actualizadas'), [onTitle, refusal]);
    return <div>
      <p>Condiciones cambiadas: {refusal?.data?.outdated?.map(item => item.id).join(', ') ?? 'según la cuenta'}</p>
      <button type="button" onClick={() => { google.held = false; onAccepted(); }}>Aceptar y continuar</button>
    </div>;
  } }));

const READY: ProjectChecks = { billing: 'enabled', vertex: 'enabled', permissions: 'enabled', credits: 'unverified', ready: true };
const flowId = 'a'.repeat(64);
/** Lo que guarda el servidor: el estado puede quedarse antiguo aunque el permiso ya no valga. */
let google: { status: string; projectId: string | null; checks: ProjectChecks | null; permission: boolean; nextChecks: ProjectChecks; saved: unknown[]; listed: number;
  access: boolean; outage: unknown; projects: { id: string; name: string }[]; wait: Promise<void> | null;
  /** Proyectos con la prueba de IA ya hecha y preparaciones pedidas al servidor. */
  tested: string[]; prepared: Record<string, unknown>[];
  /** Quedan condiciones de Uonify por aceptar: el servidor rechaza todo lo de Google. */
  held: boolean };
const SETUP = '/connections/google-cloud/setup';
const connection = () => ({ status: google.status, email: 'owner@example.test', projectId: google.projectId, projectName: google.projectId ? 'Mi proyecto' : null, checks: google.checks });
/** Elegir un proyecto solo lo consulta: el proyecto de Uony no cambia aquí. */
const consult = (body: unknown) => {
  const { projectId } = body as { projectId: string };
  return { connection: connection(), candidate: { projectId, projectName: 'Mi proyecto', checks: google.nextChecks, prepared: google.nextChecks.ready && google.tested.includes(projectId) } };
};
const expired = () => new ApiError(409, { error: 'reauthorize', message: 'Google necesita que vuelvas a autorizar esta conexión.' });
const refuse = () => { google.status = 'reauthorize'; return expired(); };

beforeEach(() => {
  google = { status: 'connected', projectId: 'customer-project', checks: READY, permission: true, nextChecks: READY, saved: [], listed: 0,
    access: true, outage: null, projects: [{ id: 'customer-project', name: 'Mi proyecto' }], wait: null, tested: ['customer-project'], prepared: [], held: false };
  vi.spyOn(window, 'focus').mockImplementation(() => undefined);
  vi.spyOn(window, 'open').mockReturnValue({ opener: window, document: { title: '', body: { textContent: '' } }, location: { replace: vi.fn() }, focus: vi.fn(), close: vi.fn(), closed: false } as unknown as Window);
  vi.spyOn(api, 'get').mockImplementation(async path => {
    if (path === '/connections/google-cloud') return { connection: connection(), available: true, accessAllowed: google.access, preparationAllowed: !google.held } as never;
    if (path === SETUP) return { operation: null, connection: connection() } as never;
    if (path === '/connections/google-cloud/projects') {
      google.listed += 1;
      if (google.wait) await google.wait;
      if (google.held) throw new ApiError(403, { error: 'profile_required', message: 'Completa primero los datos de tu cuenta para conectar Google.',
        outdated: [{ id: 'terms', version: '2026-12-04', acceptedVersion: '2026-09-27' }, { id: 'privacy', version: '2026-11-09', acceptedVersion: '2026-09-27' }] });
      if (google.outage) throw google.outage;
      if (!google.permission) throw refuse();
      return { projects: google.projects } as never;
    }
    if (path === `/connections/google-cloud/flows/${flowId}`) { google.status = 'connected'; google.permission = true; return { status: 'success' } as never; }
    throw new Error(`Consulta inesperada: ${path}`);
  });
  vi.spyOn(api, 'post').mockImplementation(async (path, body) => {
    if (path !== SETUP) return { authUrl: 'https://accounts.google.com/o/oauth2/v2/auth', flowId } as never;
    // Una preparación nueva para un proyecto ya preparado lo convierte en el de Uony sin otra prueba de IA.
    const request = body as { requestId: string; projectId: string };
    google.prepared.push(request);
    const done = google.nextChecks.ready && google.tested.includes(request.projectId);
    if (done) { google.projectId = request.projectId; google.checks = google.nextChecks; }
    return { connection: connection(), operation: { id: request.requestId, status: done ? 'ready' : 'action_required', step: done ? 'complete' : 'model', projectId: request.projectId, projectName: 'Mi proyecto',
      message: '', canResume: !done, modelTest: done ? 'passed' : 'not_started', modelTestConsent: false, billingAccountName: null } } as never;
  });
  vi.spyOn(api, 'put').mockImplementation(async (_path, body) => {
    google.saved.push(body);
    if (!google.permission) throw refuse();
    return consult(body) as never;
  });
});
afterEach(() => vi.restoreAllMocks());

type CardProps = { onReady?: (message: string) => void; checkPermission?: boolean; onUnconfirmed?: (reason: 'checking' | 'failed' | null) => void; onHeld?: (title: string | null) => void; onBusyChange?: (busy: boolean) => void; visible?: boolean };
/** Varias tarjetas a la vez comparten la misma consulta de la conexión, como en la conversación. */
function mount(props: CardProps = {}, ...others: CardProps[]) {
  const cache = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return Object.assign(render(<QueryClientProvider client={cache}>{[props, ...others].map((card, index) => <GoogleCloudConnection key={index} account="owner@example.test" {...card} />)}</QueryClientProvider>), { cache });
}
/** La conexión cambia por otro lado (otra pantalla, otra pestaña) y las tarjetas se enteran. */
const refresh = (cache: QueryClient) => act(() => cache.invalidateQueries({ queryKey: ['google-cloud', 'owner@example.test'] }));
const nothingVerified = () => {
  expect(screen.queryByText('Proyecto comprobado')).not.toBeInTheDocument();
  expect(screen.queryByText('Comprobado')).not.toBeInTheDocument();
  expect(screen.queryByText('Conectada')).not.toBeInTheDocument();
};

it('con el permiso caducado no enseña nada como comprobado y un clic lo deja listo sin volver a elegir proyecto', async () => {
  google.status = 'reauthorize'; google.permission = false;
  const ready = vi.fn();
  mount({ onReady: ready });
  expect(await screen.findByText('El permiso de Google ha caducado')).toBeVisible();
  expect(screen.getByText('Vuelve a autorizarlo con owner@example.test. Tu proyecto «Mi proyecto» se conserva.')).toBeVisible();
  nothingVerified();
  await userEvent.click(screen.getByRole('button', { name: 'Volver a autorizar Google' }));
  expect(await screen.findByText(CONNECTION_READY, undefined, { timeout: 4000 })).toBeVisible();
  expect(google.saved).toEqual([{ projectId: 'customer-project' }]);
  expect(ready).toHaveBeenCalledOnce();
  expect(ready).toHaveBeenCalledWith(CONNECTION_READY);
  // El proyecto de Uony ya estaba preparado: se comprueba, no se vuelve a preparar.
  expect(google.prepared).toEqual([]);
  expect(screen.getByText('Proyecto comprobado')).toBeVisible();
  expect(screen.getAllByText('Comprobado')).toHaveLength(3);
  expect(screen.queryByLabelText('Proyecto de Google Cloud')).not.toBeInTheDocument();
  expect(google.listed).toBe(0);
  expect(screen.queryByText(/Revisa las comprobaciones/)).not.toBeInTheDocument();
});

it('si tras reautorizar al proyecto le falta algo, no lo da por listo y ofrece prepararlo ahí mismo', async () => {
  google.status = 'reauthorize'; google.permission = false;
  google.nextChecks = { billing: 'missing', vertex: 'enabled', permissions: 'unknown', credits: 'unverified', ready: false };
  const ready = vi.fn();
  mount({ onReady: ready, checkPermission: true });
  await userEvent.click(await screen.findByRole('button', { name: 'Volver a autorizar Google' }));
  expect(await screen.findByRole('heading', { name: 'Este proyecto aún no está listo para Uony' }, { timeout: 4000 })).toBeVisible();
  expect(ready).not.toHaveBeenCalled();
  expect(screen.queryByText('Proyecto comprobado')).not.toBeInTheDocument();
  expect(screen.queryByText('Comprobando tu conexión')).not.toBeInTheDocument();
  expect(screen.getByText('Por configurar')).toBeVisible();
  expect(screen.getByRole('button', { name: 'Preparar este proyecto' })).toBeDisabled();
  // Es el mismo proyecto con el que ya trabaja Uony: no hay otro «anterior» que nombrar.
  expect(screen.queryByText(/Uony sigue trabajando/)).not.toBeInTheDocument();
  expect(google.saved).toEqual([{ projectId: 'customer-project' }]);
  expect(google.prepared).toEqual([]);
});

it('un «conectado» antiguo no se enseña como comprobado: al abrir confirma el permiso y pide autorizar', async () => {
  google.permission = false;
  mount({ checkPermission: true });
  expect(await screen.findByRole('button', { name: 'Volver a autorizar Google' })).toBeVisible();
  nothingVerified();
  expect(google.listed).toBe(1);
  expect(google.saved).toEqual([]);
});

it('con el permiso vigente, confirmarlo al abrir no cambia nada ni vuelve a guardar el proyecto', async () => {
  mount({ checkPermission: true });
  expect(await screen.findByText('Proyecto comprobado')).toBeVisible();
  await waitFor(() => expect(screen.getByRole('button', { name: 'Revisar proyectos' })).toBeEnabled());
  expect(google.listed).toBe(1);
  expect(google.saved).toEqual([]);
});

it('un fallo de permiso al revisar proyectos cambia la tarjeta en vez de dejarla en verde', async () => {
  google.permission = false;
  mount();
  await userEvent.click(await screen.findByRole('button', { name: 'Revisar proyectos' }));
  expect(await screen.findByRole('button', { name: 'Volver a autorizar Google' })).toBeVisible();
  expect(screen.getByText('El permiso de Google ha caducado')).toBeVisible();
  nothingVerified();
});

it('guardar un proyecto que queda listo lo anuncia, avisa y recoge el selector', async () => {
  google.projectId = null; google.checks = null;
  const ready = vi.fn();
  mount({ onReady: ready });
  await userEvent.click(await screen.findByRole('button', { name: 'Ver mis proyectos' }));
  await userEvent.selectOptions(await screen.findByLabelText('Proyecto de Google Cloud'), 'customer-project');
  await userEvent.click(screen.getByRole('button', { name: 'Guardar y comprobar proyecto' }));
  expect(await screen.findByText(PROJECT_READY)).toBeVisible();
  expect(ready).toHaveBeenCalledOnce();
  expect(ready).toHaveBeenCalledWith(PROJECT_READY);
  expect(screen.queryByLabelText('Proyecto de Google Cloud')).not.toBeInTheDocument();
  // Consultarlo no lo activa: pasa a ser el de Uony con una preparación nueva, sin autorizar ninguna prueba de IA.
  expect(google.saved).toEqual([{ projectId: 'customer-project' }]);
  expect(google.prepared).toEqual([{ requestId: expect.stringMatching(/^[0-9a-f-]{36}$/), mode: 'existing', projectId: 'customer-project', configurationApproved: true }]);
  expect(screen.getByText('Proyecto comprobado')).toBeVisible();
});

it('con dos tarjetas a la vez, reautorizar en una no deja la otra en «Comprobando tu conexión»', async () => {
  google.status = 'reauthorize'; google.permission = false;
  const used = vi.fn(), other = vi.fn();
  mount({ onReady: used, checkPermission: true }, { onReady: other, checkPermission: true });
  const [authorize] = await screen.findAllByRole('button', { name: 'Volver a autorizar Google' });
  expect(screen.getAllByText('El permiso de Google ha caducado')).toHaveLength(2);
  await userEvent.click(authorize);
  expect(await screen.findByText(CONNECTION_READY, undefined, { timeout: 4000 })).toBeVisible();
  await waitFor(() => expect(screen.getAllByRole('heading', { name: 'Proyecto comprobado' })).toHaveLength(2));
  expect(screen.queryByText('Comprobando tu conexión')).not.toBeInTheDocument();
  for (const button of screen.getAllByRole('button', { name: 'Revisar proyectos' })) expect(button).toBeEnabled();
  expect(screen.getAllByText('Conectada')).toHaveLength(2);
  // La otra no repite la pregunta: Google acaba de confirmar el permiso en la primera. No guarda nada ni se da por gestionada.
  expect(google.listed).toBe(0);
  expect(google.saved).toEqual([{ projectId: 'customer-project' }]);
  expect(used).toHaveBeenCalledOnce();
  expect(other).not.toHaveBeenCalled();
});

it.each([
  ['Google no está disponible', () => new ApiError(503, { error: 'google_unavailable', message: 'Google no responde.' })],
  ['falla la red', () => new TypeError('Failed to fetch')],
])('si al abrir %s, no da nada por comprobado y deja volver a comprobar', async (_case, failure) => {
  google.outage = failure();
  const doubt = vi.fn();
  mount({ checkPermission: true, onUnconfirmed: doubt });
  expect(await screen.findByRole('heading', { name: 'No he podido comprobar tu conexión' })).toBeVisible();
  expect(doubt.mock.calls.map(call => call[0])).toEqual([null, 'checking', 'failed']);
  expect(screen.getByText('Google no ha respondido, así que no doy nada por comprobado. Tu cuenta y tu proyecto se conservan.')).toBeVisible();
  nothingVerified();
  expect(screen.queryByRole('button', { name: 'Revisar proyectos' })).not.toBeInTheDocument();
  google.outage = null;
  await userEvent.click(screen.getByRole('button', { name: 'Volver a comprobar' }));
  expect(await screen.findByText('Proyecto comprobado')).toBeVisible();
  expect(screen.getByText('Conectada')).toBeVisible();
  expect(doubt).toHaveBeenLastCalledWith(null);
  // Volver a comprobar pregunta a Google; no reescribe el proyecto guardado.
  expect(google.listed).toBe(2);
  expect(google.saved).toEqual([]);
});

it('sin acceso vigente a Uonify no enseña lo guardado como comprobado ni pregunta a Google', async () => {
  google.access = false;
  mount({ checkPermission: true });
  expect(await screen.findByText('Necesitas una prueba o suscripción vigente de Uonify para utilizar esta conexión.')).toBeVisible();
  nothingVerified();
  expect(screen.queryByText('Comprobando tu conexión')).not.toBeInTheDocument();
  expect(google.listed).toBe(0);
});

it('enseña el nombre del proyecto y nunca su identificador, salvo para distinguir dos que se llaman igual', async () => {
  google.projects = [{ id: 'customer-project', name: 'Mi proyecto' }, { id: 'tienda-1', name: 'Tienda' }, { id: 'tienda-2', name: 'Tienda' }];
  mount({ checkPermission: true });
  expect(await screen.findByText('Proyecto comprobado')).toBeVisible();
  expect(screen.getByText('Mi proyecto')).toBeVisible();
  expect(screen.queryByText(/customer-project/)).not.toBeInTheDocument();
  await userEvent.click(await screen.findByRole('button', { name: 'Revisar proyectos' }));
  const options = within(await screen.findByLabelText('Proyecto de Google Cloud')).getAllByRole('option').map(option => option.textContent);
  expect(options).toEqual(['Elige un proyecto', 'Mi proyecto', 'Tienda · tienda-1', 'Tienda · tienda-2']);
});

it('si se vuelve de Google con «He cerrado la ventana», la tarjeta sigue ocupada mientras comprueba el proyecto', async () => {
  google.status = 'reauthorize'; google.permission = false;
  vi.spyOn(api, 'delete').mockResolvedValue({} as never);
  let release = () => {};
  const saving = new Promise<void>(resolve => { release = resolve; });
  vi.mocked(api.put).mockImplementation(async (_path, body) => {
    google.saved.push(body);
    await saving;
    return consult(body) as never;
  });
  const busy = vi.fn(), ready = vi.fn();
  mount({ checkPermission: true, onBusyChange: busy, onReady: ready });
  await userEvent.click(await screen.findByRole('button', { name: 'Volver a autorizar Google' }));
  // El cliente ya ha autorizado en la ventana de Google y vuelve antes de que el sondeo lo detecte.
  google.status = 'connected'; google.permission = true;
  await userEvent.click(await screen.findByRole('button', { name: 'He cerrado la ventana · reintentar' }));
  expect(await screen.findByRole('region', { name: 'Comprobando tu proyecto' })).toBeVisible();
  expect(busy).toHaveBeenLastCalledWith(true);
  expect(screen.getByRole('button', { name: 'Revisar facturación y créditos ↗', hidden: true })).toBeDisabled();
  // La vuelta de la ventana trae su propia respuesta de Google: no se pregunta dos veces.
  expect(google.listed).toBe(0);
  release();
  expect(await screen.findByText('Proyecto comprobado')).toBeVisible();
  await waitFor(() => expect(busy).toHaveBeenLastCalledWith(false));
  expect(ready).toHaveBeenCalledOnce();
  expect(google.listed).toBe(0);
});

it('una tarjeta recogida no pregunta a Google: confirma el permiso cuando se despliega', async () => {
  const doubt = vi.fn();
  const cache = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const card = (visible: boolean) => <QueryClientProvider client={cache}><GoogleCloudConnection account="owner@example.test" checkPermission onUnconfirmed={doubt} visible={visible} /></QueryClientProvider>;
  const view = render(card(false));
  expect(await screen.findByText('Comprobando tu conexión')).toBeInTheDocument();
  expect(google.listed).toBe(0);
  // Recogida enseña el estado guardado en su cabecera: no anuncia una comprobación que no está haciendo.
  expect(doubt.mock.calls.every(call => call[0] === null)).toBe(true);
  view.rerender(card(true));
  expect(await screen.findByText('Proyecto comprobado')).toBeVisible();
  expect(google.listed).toBe(1);
  expect(doubt).toHaveBeenLastCalledWith(null);
  // Al recogerla y desplegarla otra vez no repite la pregunta: el permiso ya está confirmado.
  view.rerender(card(false)); view.rerender(card(true));
  expect(google.listed).toBe(1);
});

it('si Google no respondía y al volver de la facturación sí da los proyectos, deja de decir que no ha respondido', async () => {
  google.outage = new ApiError(503, { error: 'google_unavailable', message: 'Google no responde.' });
  mount({ checkPermission: true });
  expect(await screen.findByRole('heading', { name: 'No he podido comprobar tu conexión' })).toBeVisible();
  google.outage = null;
  await userEvent.click(screen.getByRole('button', { name: 'Revisar facturación y créditos ↗', hidden: true }));
  await userEvent.click(await screen.findByRole('button', { name: 'Ya he terminado · comprobar cuenta' }));
  expect(await screen.findByLabelText('Proyecto de Google Cloud')).toBeVisible();
  expect(screen.queryByRole('heading', { name: 'No he podido comprobar tu conexión' })).not.toBeInTheDocument();
  expect(screen.queryByText(/Google no ha respondido/)).not.toBeInTheDocument();
  expect(screen.getByText('Cuenta de Google conectada')).toBeVisible();
  expect(screen.getByText('Conectada')).toBeVisible();
  expect(google.saved).toEqual([]);
});

it('varias tarjetas a la vista comparten una sola pregunta a Google, y la oculta no pregunta', async () => {
  const { cache } = mount({ checkPermission: true }, { checkPermission: true }, { checkPermission: true, visible: false });
  await waitFor(() => expect(screen.getAllByRole('heading', { name: 'Proyecto comprobado' })).toHaveLength(2));
  expect(google.listed).toBe(1);
  // La conexión deja de valer y vuelve por otro lado: una pregunta más para todas, ninguna de la oculta.
  google.status = 'reauthorize';
  await refresh(cache);
  expect(await screen.findAllByRole('button', { name: 'Volver a autorizar Google' })).toHaveLength(3);
  google.status = 'connected';
  await refresh(cache);
  await waitFor(() => expect(screen.getAllByRole('heading', { name: 'Proyecto comprobado' })).toHaveLength(2));
  expect(google.listed).toBe(2);
  expect(google.saved).toEqual([]);
});

it('con el permiso caducado y dos tarjetas a la vista, una sola pregunta deja a las dos pidiendo autorizar', async () => {
  google.permission = false;
  const first = vi.fn(), second = vi.fn();
  mount({ checkPermission: true, onUnconfirmed: first }, { checkPermission: true, onUnconfirmed: second });
  expect(await screen.findAllByRole('button', { name: 'Volver a autorizar Google' })).toHaveLength(2);
  expect(google.listed).toBe(1);
  // Ninguna pasa por «No he podido comprobar tu conexión» mientras se refresca el estado.
  for (const doubt of [first, second]) expect(doubt.mock.calls.map(call => call[0])).not.toContain('failed');
  expect(screen.queryByRole('heading', { name: 'No he podido comprobar tu conexión' })).not.toBeInTheDocument();
  nothingVerified();
});

it('recogerla mientras pregunta no corta la pregunta ni la da por conectada sin confirmar', async () => {
  let answer = () => {};
  google.wait = new Promise<void>(resolve => { answer = resolve; });
  const doubt = vi.fn();
  const cache = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const card = (visible: boolean) => <QueryClientProvider client={cache}><GoogleCloudConnection account="owner@example.test" checkPermission onUnconfirmed={doubt} visible={visible} /></QueryClientProvider>;
  const view = render(card(true));
  await waitFor(() => expect(doubt).toHaveBeenLastCalledWith('checking'));
  view.rerender(card(false));
  expect(doubt).toHaveBeenLastCalledWith('checking');
  answer();
  await waitFor(() => expect(doubt).toHaveBeenLastCalledWith(null));
  view.rerender(card(true));
  expect(await screen.findByText('Proyecto comprobado')).toBeVisible();
  expect(google.listed).toBe(1);
});

it('con condiciones de Uonify por aceptar no pregunta a Google ni le echa la culpa: las pide y, al aceptarlas, comprueba sola', async () => {
  google.held = true;
  const onUnconfirmed = vi.fn();
  const onHeld = vi.fn();
  mount({ checkPermission: true, onUnconfirmed, onHeld });
  const terms = await screen.findByRole('region', { name: 'Condiciones actualizadas' });
  expect(within(terms).getByRole('heading', { name: 'Condiciones actualizadas' })).toBeVisible();
  expect(within(terms).getByText('Condiciones cambiadas: según la cuenta')).toBeVisible();
  expect(google.listed).toBe(0);
  // La cabecera de la tarjeta recibe el título de lo que se pide, y nunca que Google haya fallado o se esté comprobando.
  expect(onHeld).toHaveBeenLastCalledWith('Condiciones actualizadas');
  expect(onUnconfirmed).not.toHaveBeenCalledWith('failed');
  expect(onUnconfirmed).not.toHaveBeenCalledWith('checking');
  expect(screen.queryByText(/Google no ha respondido/)).not.toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Volver a comprobar' })).not.toBeInTheDocument();
  expect(screen.queryByText('Comprobando tu conexión')).not.toBeInTheDocument();
  nothingVerified();
  await userEvent.click(within(terms).getByRole('button', { name: 'Aceptar y continuar' }));
  expect(await screen.findByText('Proyecto comprobado')).toBeVisible();
  expect(screen.queryByRole('region', { name: 'Condiciones actualizadas' })).not.toBeInTheDocument();
  expect(google.listed).toBe(1);
  expect(onHeld).toHaveBeenLastCalledWith(null);
  expect(onUnconfirmed).toHaveBeenCalledWith('checking');
  expect(onUnconfirmed).toHaveBeenLastCalledWith(null);
});

it.each([[true, 'con el bloque de condiciones ya visto'], [false, 'sin haberlo visto']])('tras volver a autorizar Google con algo pendiente en Uonify, mientras comprueba la cabecera ni da la conexión por buena ni recibe un título viejo (%s: %s)', async before => {
  // El servidor rechaza la comprobación del proyecto: ahora faltan datos de la cuenta, no las condiciones de antes.
  let answer = () => undefined as void;
  const checking = new Promise<void>(resolve => { answer = resolve; });
  vi.mocked(api.put).mockImplementation(async () => { await checking;
    throw new ApiError(403, { error: 'profile_required', message: 'Completa primero los datos de tu cuenta para conectar Google.', outdated: [] }); });
  google.held = true;
  if (!before) { google.status = 'reauthorize'; google.permission = false; }
  const onHeld = vi.fn();
  const view = mount({ checkPermission: true, onHeld });
  if (before) {
    expect(await screen.findByRole('region', { name: 'Condiciones actualizadas' })).toBeVisible();
    expect(onHeld).toHaveBeenLastCalledWith('Condiciones actualizadas');
    // El permiso de Google caduca con las condiciones aún sin aceptar.
    google.status = 'reauthorize'; google.permission = false;
    await refresh(view.cache);
  }
  await userEvent.click(await screen.findByRole('button', { name: 'Volver a autorizar Google' }));
  expect(onHeld).toHaveBeenLastCalledWith(null);
  expect(await screen.findByRole('region', { name: 'Comprobando tu proyecto' }, { timeout: 4000 })).toBeVisible();
  // Uonify sigue esperando algo, pero su bloque no está a la vista: ni «nada pendiente» ni el título de antes.
  expect(onHeld).toHaveBeenLastCalledWith('');
  expect(onHeld).not.toHaveBeenCalledWith('Completa los datos de tu cuenta');
  answer();
  expect(await screen.findByRole('region', { name: 'Completa los datos de tu cuenta' })).toBeVisible();
  expect(onHeld).toHaveBeenLastCalledWith('Completa los datos de tu cuenta');
  // Al aceptar deja de esperar: el título se borra y la cabecera vuelve a contar lo de Google.
  vi.mocked(api.put).mockImplementation(async (_path, body) => consult(body) as never);
  await userEvent.click(screen.getByRole('button', { name: 'Aceptar y continuar' }));
  await waitFor(() => expect(onHeld).toHaveBeenLastCalledWith(null));
});

it('si las condiciones cambian con la tarjeta abierta, pide las que dice el servidor y luego vuelve a preguntar a Google', async () => {
  let release = () => undefined as void;
  google.wait = new Promise<void>(resolve => { release = resolve; });
  mount({ checkPermission: true });
  expect(await screen.findByText('Comprobando tu conexión')).toBeVisible();
  google.held = true;
  release();
  const terms = await screen.findByRole('region', { name: 'Condiciones actualizadas' });
  expect(within(terms).getByText('Condiciones cambiadas: terms, privacy')).toBeVisible();
  expect(screen.queryByText(/Google no ha respondido/)).not.toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Volver a comprobar' })).not.toBeInTheDocument();
  nothingVerified();
  google.wait = null;
  await userEvent.click(within(terms).getByRole('button', { name: 'Aceptar y continuar' }));
  expect(await screen.findByText('Proyecto comprobado')).toBeVisible();
  expect(google.listed).toBe(2);
});
