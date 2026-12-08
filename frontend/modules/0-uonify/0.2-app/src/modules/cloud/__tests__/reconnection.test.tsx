import { act, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { api, ApiError } from '@/shared/api/client';
import { GoogleCloudConnection } from '../components/GoogleCloudConnection';
import { CONNECTION_READY, type ProjectChecks } from '../model/projectChecks';

vi.mock('@/modules/auth', () => ({ currentAccountEmail: () => 'owner@example.test' }));

const READY: ProjectChecks = { billing: 'enabled', vertex: 'enabled', permissions: 'enabled', credits: 'unverified', ready: true };
const flowId = 'a'.repeat(64);
/** Lo que guarda el servidor: el estado puede quedarse antiguo aunque el permiso ya no valga. */
let google: { status: string; projectId: string | null; checks: ProjectChecks | null; permission: boolean; nextChecks: ProjectChecks; saved: unknown[]; listed: number;
  access: boolean; outage: unknown; projects: { id: string; name: string }[]; wait: Promise<void> | null };
const expired = () => new ApiError(409, { error: 'reauthorize', message: 'Google necesita que vuelvas a autorizar esta conexión.' });
const refuse = () => { google.status = 'reauthorize'; return expired(); };

beforeEach(() => {
  google = { status: 'connected', projectId: 'customer-project', checks: READY, permission: true, nextChecks: READY, saved: [], listed: 0,
    access: true, outage: null, projects: [{ id: 'customer-project', name: 'Mi proyecto' }], wait: null };
  vi.spyOn(window, 'focus').mockImplementation(() => undefined);
  vi.spyOn(window, 'open').mockReturnValue({ opener: window, document: { title: '', body: { textContent: '' } }, location: { replace: vi.fn() }, focus: vi.fn(), close: vi.fn(), closed: false } as unknown as Window);
  vi.spyOn(api, 'get').mockImplementation(async path => {
    if (path === '/connections/google-cloud') return { connection: { status: google.status, email: 'owner@example.test', projectId: google.projectId, projectName: google.projectId ? 'Mi proyecto' : null, checks: google.checks }, available: true, accessAllowed: google.access } as never;
    if (path === '/connections/google-cloud/projects') {
      google.listed += 1;
      if (google.wait) await google.wait;
      if (google.outage) throw google.outage;
      if (!google.permission) throw refuse();
      return { projects: google.projects } as never;
    }
    if (path === `/connections/google-cloud/flows/${flowId}`) { google.status = 'connected'; google.permission = true; return { status: 'success' } as never; }
    throw new Error(`Consulta inesperada: ${path}`);
  });
  vi.spyOn(api, 'post').mockResolvedValue({ authUrl: 'https://accounts.google.com/o/oauth2/v2/auth', flowId });
  vi.spyOn(api, 'put').mockImplementation(async (_path, body) => {
    google.saved.push(body);
    if (!google.permission) throw refuse();
    google.projectId = (body as { projectId: string }).projectId; google.checks = google.nextChecks;
    return {} as never;
  });
});
afterEach(() => vi.restoreAllMocks());

type CardProps = { onReady?: () => void; checkPermission?: boolean; onUnconfirmed?: (reason: 'checking' | 'failed' | null) => void; onBusyChange?: (busy: boolean) => void; visible?: boolean };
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
  expect(screen.getByText('Proyecto comprobado')).toBeVisible();
  expect(screen.getAllByText('Comprobado')).toHaveLength(3);
  expect(screen.queryByLabelText('Proyecto de Google Cloud')).not.toBeInTheDocument();
  expect(google.listed).toBe(0);
  expect(screen.queryByText(/Revisa las comprobaciones/)).not.toBeInTheDocument();
});

it('si tras reautorizar al proyecto le falta algo, lo dice en llano y no lo da por listo', async () => {
  google.status = 'reauthorize'; google.permission = false;
  google.nextChecks = { billing: 'missing', vertex: 'enabled', permissions: 'unknown', credits: 'unverified', ready: false };
  const ready = vi.fn();
  mount({ onReady: ready, checkPermission: true });
  await userEvent.click(await screen.findByRole('button', { name: 'Volver a autorizar Google' }));
  expect(await screen.findByText('Google está conectado, pero tu proyecto aún no está listo. Falta configurar la facturación de Google. No he podido comprobar los permisos de uso. Complétalo en Google y vuelve a comprobar.', undefined, { timeout: 4000 })).toBeVisible();
  expect(ready).not.toHaveBeenCalled();
  expect(screen.queryByText('Proyecto comprobado')).not.toBeInTheDocument();
  expect(screen.queryByText('Comprobando tu conexión')).not.toBeInTheDocument();
  expect(screen.getByRole('heading', { name: 'Revisa tu proyecto' })).toBeVisible();
  expect(screen.getByText('Por configurar')).toBeVisible();
  // Corregido en Google, basta volver a comprobar el mismo proyecto.
  google.nextChecks = READY;
  await userEvent.click(screen.getByRole('button', { name: 'Volver a comprobar' }));
  expect(await screen.findByText(CONNECTION_READY)).toBeVisible();
  expect(google.saved).toEqual([{ projectId: 'customer-project' }, { projectId: 'customer-project' }]);
  expect(ready).toHaveBeenCalledOnce();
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
  expect(await screen.findByText(CONNECTION_READY)).toBeVisible();
  expect(ready).toHaveBeenCalledOnce();
  expect(screen.queryByLabelText('Proyecto de Google Cloud')).not.toBeInTheDocument();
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
    google.checks = google.nextChecks;
    return {} as never;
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
