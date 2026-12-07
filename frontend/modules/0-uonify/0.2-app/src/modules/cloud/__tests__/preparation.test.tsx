import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { api, ApiError } from '@/shared/api/client';
import { GoogleCloudConnection } from '../components/GoogleCloudConnection';
import type { ProjectChecks } from '../model/projectChecks';
import { MODEL_CONSENT, MODEL_RETRY_CONSENT, PROJECT_READY, type PreparationOperation } from '../model/preparation';

// La aceptación tiene sus pruebas en el módulo de cuenta: aquí basta con saber qué recibe y cuándo se acepta.
vi.mock('@/modules/auth', () => ({ currentAccountEmail: () => 'owner@example.test',
  UpdatedTerms: ({ refusal, onAccepted }: { refusal?: { data?: { outdated?: { id: string }[] } }; onAccepted: () => void }) => <div>
    <p>Condiciones cambiadas: {refusal?.data?.outdated?.map(item => item.id).join(', ') ?? 'según la cuenta'}</p>
    <button type="button" onClick={() => { google.allowed = true; onAccepted(); }}>Aceptar y continuar</button>
  </div> }));

const SETUP = '/connections/google-cloud/setup';
const READY: ProjectChecks = { billing: 'enabled', vertex: 'enabled', permissions: 'enabled', credits: 'unverified', ready: true };
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
type Body = Record<string, unknown> & { requestId: string };
interface Project { name: string; checks: ProjectChecks; tested: boolean }
/**
 * Servidor simulado con el contrato de H2: elegir un proyecto solo lo consulta, y el proyecto de Uony
 * cambia únicamente cuando una preparación nueva llega a «Listo».
 */
let google: {
  active: string | null; stored: ProjectChecks | null; status: string; projects: Record<string, Project>; operations: PreparationOperation[];
  model: 'passed' | 'unknown' | 'waiting'; posts: Body[]; diagnostics: number; limit: boolean; allowed: boolean;
  accounts: { name: string; displayName: string; open: boolean }[]; gate: Promise<void> | null;
};
const connection = () => ({ status: google.status, email: 'owner@example.test', projectId: google.active, projectName: google.active ? google.projects[google.active].name : null, checks: google.stored });
const refused = () => new ApiError(403, { error: 'profile_required', message: 'Completa primero los datos de tu cuenta para conectar Google.',
  outdated: [{ id: 'terms', version: '2026-12-04', acceptedVersion: '2026-09-27' }] });
const official = (path: string, projectId: string) => `https://console.cloud.google.com${path}?project=${projectId}&authuser=owner%40example.test`;

function prepare(body: Body) {
  google.posts.push(body);
  let operation = google.operations.find(item => item.id === body.requestId);
  if (!operation) {
    if (google.limit) throw new ApiError(429, { error: 'setup_limit', message: 'Has alcanzado el límite de cinco preparaciones en 24 horas. Retoma una existente o vuelve a intentarlo más tarde.' });
    const source = google.operations.find(item => item.id === body.retryOf);
    const projectId = source?.projectId ?? String(body.projectId);
    operation = { id: body.requestId, status: 'preparing', step: 'project', projectId, projectName: google.projects[projectId].name, message: '', canResume: true,
      modelTest: 'not_started', modelTestConsent: !!body.modelTestConsent, billingAccountName: (body.billingAccountName as string | undefined) ?? source?.billingAccountName ?? null };
    google.operations.push(operation);
  } else {
    if (body.modelTestConsent) operation.modelTestConsent = true;
    if (body.billingAccountName) operation.billingAccountName = String(body.billingAccountName);
  }
  const project = google.projects[operation.projectId ?? ''];
  // Una prueba incierta o ya pasada es un resultado guardado: releerla ni la repite ni activa nada.
  if (operation.modelTest !== 'not_started') return operation;
  const billing = operation.billingAccountName ? 'enabled' : project.checks.billing;
  project.checks = { ...project.checks, billing, vertex: 'enabled', ready: billing === 'enabled' && project.checks.permissions === 'enabled' };
  if (!project.checks.ready) {
    const missing = billing !== 'enabled';
    return Object.assign(operation, { status: 'action_required', step: missing ? 'billing' : 'permissions', recovery: missing
      ? { kind: 'billing', label: 'Revisar facturación en Google', message: 'Comprueba que tu facturación está activa.', url: official('/billing', operation.projectId ?? '') }
      : { kind: 'permissions', label: 'Revisar permisos en Google', message: 'Tu cuenta necesita permiso para preparar y utilizar la IA de este proyecto. Si pertenece a una empresa, su administrador puede ayudarte.', url: official('/iam-admin/iam', operation.projectId ?? '') } });
  }
  const done = () => {
    project.tested = true;
    Object.assign(operation, { status: 'ready', step: 'complete', modelTest: 'passed', recovery: null, accessCheck: null, canResume: true, canDiagnose: false });
    if (google.operations.at(-1) === operation) { google.active = operation.projectId; google.stored = project.checks; }
    return operation;
  };
  if (project.tested) return done();
  if (!operation.modelTestConsent) return Object.assign(operation, { status: 'action_required', step: 'model', recovery: { kind: 'model', label: 'Revisar disponibilidad de IA en Google', message: 'Comprueba los permisos.', url: official('/iam-admin/quotas', operation.projectId ?? '') } });
  if (google.model === 'waiting') return Object.assign(operation, { status: 'preparing', step: 'model', canResume: false, canDiagnose: true, accessCheck: { status: 'waiting', nextCheckAt: new Date(Date.now() - 1000).toISOString(), message: 'Google está preparando el acceso.' } });
  if (google.model === 'unknown') return Object.assign(operation, { status: 'unknown', step: 'model', modelTest: 'unknown', canResume: false, canRetryModel: true,
    recovery: { kind: 'retry_model', label: 'Autorizar una nueva prueba', message: 'La comprobación anterior pudo consumir saldo.', url: null } });
  return done();
}

beforeEach(() => {
  google = { active: 'actual', stored: READY, status: 'connected', operations: [], model: 'passed', posts: [], diagnostics: 0, limit: false, allowed: true, accounts: [], gate: null,
    projects: { actual: { name: 'Tienda actual', checks: READY, tested: true },
      nuevo: { name: 'Tienda nueva', checks: { billing: 'enabled', vertex: 'missing', permissions: 'enabled', credits: 'unverified', ready: false }, tested: false } } };
  vi.spyOn(api, 'get').mockImplementation(async path => {
    if (path === '/connections/google-cloud') return { connection: connection(), available: true, accessAllowed: true, preparationAllowed: google.allowed } as never;
    if (!google.allowed) throw refused();
    if (path === '/connections/google-cloud/projects') return { projects: Object.entries(google.projects).map(([id, project]) => ({ id, name: project.name })) } as never;
    if (path === '/connections/google-cloud/billing-accounts') return { accounts: google.accounts } as never;
    if (path === SETUP) { if (google.gate) await google.gate; return { operation: google.operations.at(-1) ?? null, connection: connection() } as never; }
    throw new Error(`Consulta inesperada: ${path}`);
  });
  vi.spyOn(api, 'put').mockImplementation(async (_path, body) => {
    const { projectId } = body as { projectId: string };
    const project = google.projects[projectId];
    return { connection: connection(), candidate: { projectId, projectName: project.name, checks: project.checks, prepared: project.checks.ready && project.tested } } as never;
  });
  vi.spyOn(api, 'post').mockImplementation(async (path, body) => {
    if (google.gate) await google.gate;
    if (!google.allowed) throw refused();
    if (path === SETUP) return { operation: { ...prepare(body as Body) }, connection: connection() } as never;
    // Revisión gratuita: Google ya da acceso; la preparación puede seguir sin otra autorización.
    google.diagnostics += 1; google.model = 'passed';
    const operation = Object.assign(google.operations.at(-1)!, { canResume: true, canDiagnose: false, accessCheck: { status: 'eligible', nextCheckAt: null, message: '' } });
    return { operation: { ...operation }, connection: connection() } as never;
  });
});
afterEach(() => vi.restoreAllMocks());

type CardProps = { onReady?: (message: string) => void; onPreparing?: (stage: 'pending' | 'running' | null) => void; short?: boolean };
const mount = (props: CardProps = {}) => render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><GoogleCloudConnection account="owner@example.test" {...props} /></QueryClientProvider>);
const pick = async (projectId: string) => {
  await userEvent.click(await screen.findByRole('button', { name: /Revisar proyectos|Cambiar de proyecto/ }));
  await userEvent.selectOptions(await screen.findByLabelText('Proyecto de Google Cloud'), projectId);
  await userEvent.click(screen.getByRole('button', { name: 'Guardar y comprobar proyecto' }));
};
const steps = () => within(screen.getByRole('region', { name: 'Preparar este proyecto' })).getAllByRole('definition').map(item => item.textContent);
const hold = () => { let release = () => {}; google.gate = new Promise<void>(resolve => { release = resolve; }); return () => { google.gate = null; release(); }; };

it('un proyecto sin preparar se prepara desde la tarjeta con la autorización del cliente, y Uony no cambia hasta «Listo»', async () => {
  const ready = vi.fn(), stage = vi.fn();
  mount({ onReady: ready, onPreparing: stage, short: true });
  await pick('nuevo');
  expect(await screen.findByRole('heading', { name: 'Este proyecto aún no está listo para Uony' })).toBeVisible();
  expect(screen.getByText('Puedo prepararlo desde aquí, sin salir de la conversación.')).toBeVisible();
  expect(screen.getByText('Tienda nueva')).toBeVisible();
  expect(steps()).toEqual(['Comprobado', 'Por activar', 'Comprobado', 'Pendiente']);
  expect(screen.getByText('Hasta que esté listo, Uony sigue trabajando con «Tienda actual».')).toBeVisible();
  // Consultarlo no lo ha convertido en el proyecto de Uony ni ha empezado nada.
  expect(google.active).toBe('actual');
  expect(google.posts).toEqual([]);
  // La tarjeta de la conversación va corta: sin la explicación larga ni los desplegables. Ningún identificador a la vista.
  expect(screen.queryByText(/Conecta Google para preparar/)).not.toBeInTheDocument();
  expect(screen.queryByText('Consumo y créditos de Google')).not.toBeInTheDocument();
  expect(screen.queryByText('Gestionar la conexión')).not.toBeInTheDocument();
  expect(screen.queryByText(/nuevo|actual$/)).not.toBeInTheDocument();
  // La casilla del coste llega sin marcar y, sin ella, no se puede preparar.
  const consent = screen.getByRole('checkbox', { name: MODEL_CONSENT });
  expect(consent).not.toBeChecked();
  expect(screen.getByRole('button', { name: 'Preparar este proyecto' })).toBeDisabled();
  await userEvent.click(consent);
  const release = hold();
  await userEvent.click(screen.getByRole('button', { name: 'Preparar este proyecto' }));
  expect(await screen.findByRole('heading', { name: 'Preparando tu proyecto' })).toBeVisible();
  expect(screen.getByText('Voy paso a paso. Puedes seguir en la conversación; te aviso al terminar.')).toBeVisible();
  expect(steps()).toEqual(['Comprobado', 'Activando…', 'Comprobado', 'Pendiente']);
  expect(screen.queryByRole('button', { name: 'Preparar este proyecto' })).not.toBeInTheDocument();
  expect(google.active).toBe('actual');
  release();
  expect(await screen.findByText(PROJECT_READY)).toBeVisible();
  expect(google.posts).toEqual([{ requestId: expect.stringMatching(UUID), mode: 'existing', projectId: 'nuevo', configurationApproved: true, modelTestConsent: true }]);
  expect(google.active).toBe('nuevo');
  expect(ready).toHaveBeenCalledOnce();
  expect(ready).toHaveBeenCalledWith(PROJECT_READY);
  expect(screen.getByRole('heading', { name: 'Proyecto comprobado' })).toBeVisible();
  expect(stage.mock.calls.map(call => call[0])).toEqual(['pending', 'running', null]);
});

it('si falta la facturación lo dice, enlaza la página oficial de Google y deja elegir una cuenta en la tarjeta', async () => {
  google.projects.nuevo.checks = { billing: 'missing', vertex: 'enabled', permissions: 'enabled', credits: 'unverified', ready: false };
  google.accounts = [{ name: 'billingAccounts/AAA-111', displayName: 'Cuenta de la tienda', open: true }, { name: 'billingAccounts/BBB-222', displayName: 'Cuenta cerrada', open: false }];
  const ready = vi.fn();
  mount({ onReady: ready });
  await pick('nuevo');
  expect(await screen.findByRole('heading', { name: 'Este proyecto aún no está listo para Uony' })).toBeVisible();
  expect(steps()).toEqual(['Por configurar', 'Comprobado', 'Comprobado', 'Pendiente']);
  await userEvent.click(screen.getByRole('checkbox', { name: MODEL_CONSENT }));
  await userEvent.click(screen.getByRole('button', { name: 'Preparar este proyecto' }));
  expect(await screen.findByRole('heading', { name: 'No he podido terminar de preparar tu proyecto' })).toBeVisible();
  expect(screen.getByText('A este proyecto le falta una cuenta de facturación activa en Google. Lo demás se conserva.')).toBeVisible();
  expect(steps()).toEqual(['Por configurar', 'Pendiente', 'Pendiente', 'Pendiente']);
  const link = screen.getByRole('link', { name: 'Revisar facturación en Google ↗' });
  expect(link).toHaveAttribute('href', official('/billing', 'nuevo'));
  expect(link).toHaveAttribute('target', '_blank');
  expect(link).toHaveAttribute('rel', 'noopener noreferrer');
  expect(screen.queryByRole('checkbox')).not.toBeInTheDocument();
  expect(google.active).toBe('actual');
  // Solo se ofrecen las cuentas de facturación abiertas del cliente.
  const accounts = await screen.findByLabelText('Facturación de Google');
  expect(within(accounts).getAllByRole('option').map(option => option.textContent)).toEqual(['Elige una cuenta', 'Cuenta de la tienda']);
  await userEvent.selectOptions(accounts, 'billingAccounts/AAA-111');
  expect(screen.getByText('Uony preparará la IA del proyecto con esta facturación.')).toBeVisible();
  await userEvent.click(screen.getByRole('button', { name: 'Volver a intentar' }));
  expect(await screen.findByText(PROJECT_READY)).toBeVisible();
  // Volver a intentar retoma la misma preparación: no empieza otra ni pide otra autorización.
  expect(google.posts[1]).toEqual({ requestId: google.posts[0].requestId, modelTestConsent: false, billingAccountName: 'billingAccounts/AAA-111', configurationApproved: true });
  expect(google.operations).toHaveLength(1);
  expect(ready).toHaveBeenCalledWith(PROJECT_READY);
});

it('una prueba de IA sin confirmar no se repite sola: pide otra autorización expresa', async () => {
  google.projects.nuevo.checks = READY; google.model = 'unknown';
  mount();
  await pick('nuevo');
  await userEvent.click(await screen.findByRole('checkbox', { name: MODEL_CONSENT }));
  await userEvent.click(screen.getByRole('button', { name: 'Preparar este proyecto' }));
  expect(await screen.findByRole('heading', { name: 'La prueba de IA no se ha confirmado' })).toBeVisible();
  expect(screen.getByText('Google no ha confirmado el resultado. No la repito por mi cuenta, porque puede tener coste.')).toBeVisible();
  expect(steps()).toEqual(['Comprobado', 'Comprobado', 'Comprobado', 'Sin confirmar']);
  expect(google.active).toBe('actual');
  // La autorización anterior no vale para otra prueba: la casilla nueva llega sin marcar.
  const again = screen.getByRole('checkbox', { name: MODEL_RETRY_CONSENT });
  expect(again).not.toBeChecked();
  expect(screen.getByRole('button', { name: 'Autorizar una nueva prueba' })).toBeDisabled();
  expect(screen.queryByRole('button', { name: 'Volver a intentar' })).not.toBeInTheDocument();
  google.model = 'passed';
  await userEvent.click(again);
  await userEvent.click(screen.getByRole('button', { name: 'Autorizar una nueva prueba' }));
  expect(await screen.findByText(PROJECT_READY)).toBeVisible();
  expect(google.posts[1]).toEqual({ requestId: expect.stringMatching(UUID), retryOf: google.posts[0].requestId, acceptAdditionalModelCost: true, modelTestConsent: true });
  expect(google.posts[1].requestId).not.toBe(google.posts[0].requestId);
  expect(google.active).toBe('nuevo');
});

it('con el tope de cinco preparaciones lo dice y no deja repetir, pero sí cambiar de proyecto', async () => {
  google.limit = true;
  mount();
  await pick('nuevo');
  await userEvent.click(await screen.findByRole('checkbox', { name: MODEL_CONSENT }));
  await userEvent.click(screen.getByRole('button', { name: 'Preparar este proyecto' }));
  expect(await screen.findByText('Has alcanzado el límite de cinco preparaciones en 24 horas. Retoma una existente o vuelve a intentarlo más tarde.')).toBeVisible();
  expect(screen.getByRole('button', { name: 'Preparar este proyecto' })).toBeDisabled();
  expect(screen.getByRole('checkbox', { name: MODEL_CONSENT })).toBeDisabled();
  expect(google.active).toBe('actual');
  await userEvent.click(screen.getByRole('button', { name: 'Cambiar de proyecto' }));
  expect(await screen.findByLabelText('Proyecto de Google Cloud')).toBeVisible();
  expect(screen.queryByRole('region', { name: 'Preparar este proyecto' })).not.toBeInTheDocument();
});

it('mientras Google da acceso espera, revisa gratis y termina sola con la autorización ya dada', async () => {
  google.projects.nuevo.checks = READY; google.model = 'waiting';
  const ready = vi.fn();
  mount({ onReady: ready });
  await pick('nuevo');
  await userEvent.click(await screen.findByRole('checkbox', { name: MODEL_CONSENT }));
  const release = hold();
  await userEvent.click(screen.getByRole('button', { name: 'Preparar este proyecto' }));
  release();
  const wait = hold();
  expect(await screen.findByText('Google está dando acceso a la IA de este proyecto. Puede tardar unos minutos; te aviso al terminar.')).toBeVisible();
  expect(screen.getByRole('heading', { name: 'Preparando tu proyecto' })).toBeVisible();
  expect(steps()).toEqual(['Comprobado', 'Comprobado', 'Comprobado', 'Esperando a Google']);
  expect(screen.queryByRole('checkbox')).not.toBeInTheDocument();
  expect(google.active).toBe('actual');
  wait();
  expect(await screen.findByText(PROJECT_READY, undefined, { timeout: 4000 })).toBeVisible();
  expect(google.diagnostics).toBe(1);
  // Sigue siendo la misma preparación autorizada: ni otra operación ni otra autorización.
  expect(google.posts).toEqual([expect.objectContaining({ modelTestConsent: true }), { requestId: google.posts[0].requestId }]);
  expect(google.operations).toHaveLength(1);
  expect(ready).toHaveBeenCalledWith(PROJECT_READY);
});

it('si el cliente empieza después otra preparación, esta se suelta sin tocar nada', async () => {
  google.projects.nuevo.checks = READY; google.model = 'waiting';
  mount();
  await pick('nuevo');
  await userEvent.click(await screen.findByRole('checkbox', { name: MODEL_CONSENT }));
  const release = hold();
  await userEvent.click(screen.getByRole('button', { name: 'Preparar este proyecto' }));
  release();
  const wait = hold();
  expect(await screen.findByText('Google está dando acceso a la IA de este proyecto. Puede tardar unos minutos; te aviso al terminar.')).toBeVisible();
  // Desde otra pestaña elige otro proyecto: la selección vigente ya no es esta.
  google.operations.push({ ...google.operations[0], id: '00000000-0000-4000-8000-000000000000', projectId: 'actual' });
  wait();
  expect(await screen.findByRole('heading', { name: 'Este proyecto aún no está listo para Uony' })).toBeVisible();
  expect(google.diagnostics).toBe(0);
  expect(google.posts).toHaveLength(1);
  expect(google.active).toBe('actual');
});

it('con condiciones de Uonify por aceptar las pide dentro de la tarjeta y, al aceptarlas, sigue con la preparación', async () => {
  google.allowed = false; google.stored = { ...READY, vertex: 'missing', ready: false };
  mount();
  const terms = await screen.findByRole('region', { name: 'Condiciones de Uonify' });
  expect(within(terms).getByText('Condiciones cambiadas: según la cuenta')).toBeVisible();
  // Mientras tanto no enseña la preparación ni pide nada más al servidor, que lo rechazaría.
  expect(screen.queryByRole('region', { name: 'Preparar este proyecto' })).not.toBeInTheDocument();
  expect(vi.mocked(api.get).mock.calls.map(([path]) => path)).toEqual(['/connections/google-cloud']);
  await userEvent.click(within(terms).getByRole('button', { name: 'Aceptar y continuar' }));
  expect(await screen.findByRole('heading', { name: 'Este proyecto aún no está listo para Uony' })).toBeVisible();
  expect(screen.queryByRole('region', { name: 'Condiciones de Uonify' })).not.toBeInTheDocument();
  // Aceptar las condiciones no autoriza el coste de la prueba de IA: esa casilla sigue siendo del cliente.
  expect(screen.getByRole('checkbox', { name: MODEL_CONSENT })).not.toBeChecked();
  expect(screen.getByRole('button', { name: 'Preparar este proyecto' })).toBeDisabled();
  expect(google.posts).toEqual([]);
});

it('si las condiciones cambian a mitad, el rechazo no se enseña como fallo: pide las que dice el servidor y luego se puede preparar', async () => {
  mount();
  await pick('nuevo');
  await userEvent.click(await screen.findByRole('checkbox', { name: MODEL_CONSENT }));
  google.allowed = false;
  await userEvent.click(screen.getByRole('button', { name: 'Preparar este proyecto' }));
  const terms = await screen.findByRole('region', { name: 'Condiciones de Uonify' });
  expect(within(terms).getByText('Condiciones cambiadas: terms')).toBeVisible();
  expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  expect(screen.queryByText(/Completa primero los datos de tu cuenta/)).not.toBeInTheDocument();
  expect(screen.queryByRole('region', { name: 'Preparar este proyecto' })).not.toBeInTheDocument();
  expect(google.posts).toEqual([]);
  await userEvent.click(within(terms).getByRole('button', { name: 'Aceptar y continuar' }));
  // Vuelve al mismo proyecto, sin preparar nada por su cuenta: el coste se autoriza de nuevo.
  const card = await screen.findByRole('region', { name: 'Preparar este proyecto' });
  expect(within(card).getByText('Tienda nueva')).toBeVisible();
  expect(screen.getByRole('checkbox', { name: MODEL_CONSENT })).not.toBeChecked();
  expect(google.posts).toEqual([]);
  await userEvent.click(screen.getByRole('checkbox', { name: MODEL_CONSENT }));
  await userEvent.click(screen.getByRole('button', { name: 'Preparar este proyecto' }));
  expect(await screen.findByText(PROJECT_READY)).toBeVisible();
  expect(google.posts).toHaveLength(1);
  expect(google.active).toBe('nuevo');
});

it('al abrir retoma la preparación guardada de ese mismo proyecto, sin enviar nada', async () => {
  google.stored = { ...READY, vertex: 'missing', ready: false };
  google.operations = [{ id: '11111111-1111-4111-8111-111111111111', status: 'unknown', step: 'model', projectId: 'actual', projectName: 'Tienda actual', message: '', canResume: false,
    modelTest: 'unknown', modelTestConsent: true, billingAccountName: null, canRetryModel: true, recovery: { kind: 'retry_model', label: 'Autorizar una nueva prueba', message: '', url: null } }];
  mount();
  expect(await screen.findByRole('heading', { name: 'La prueba de IA no se ha confirmado' })).toBeVisible();
  expect(steps()).toEqual(['Comprobado', 'Comprobado', 'Comprobado', 'Sin confirmar']);
  expect(screen.getByRole('checkbox', { name: MODEL_RETRY_CONSENT })).not.toBeChecked();
  // Es el propio proyecto de Uony: no hay otro que nombrar.
  expect(screen.queryByText(/Uony sigue trabajando/)).not.toBeInTheDocument();
  expect(google.posts).toEqual([]);
});

it('una preparación guardada de otro proyecto no se retoma', async () => {
  google.stored = { ...READY, vertex: 'missing', ready: false };
  google.operations = [{ id: '22222222-2222-4222-8222-222222222222', status: 'unknown', step: 'model', projectId: 'nuevo', projectName: 'Tienda nueva', message: '', canResume: false,
    modelTest: 'unknown', modelTestConsent: true, billingAccountName: null, canRetryModel: true }];
  mount();
  expect(await screen.findByRole('heading', { name: 'Este proyecto aún no está listo para Uony' })).toBeVisible();
  await waitFor(() => expect(screen.getByRole('checkbox', { name: MODEL_CONSENT })).toBeEnabled());
  expect(screen.queryByRole('heading', { name: 'La prueba de IA no se ha confirmado' })).not.toBeInTheDocument();
});

it('cada vez que se elige un proyecto ya preparado se activa con un identificador nuevo y sin prueba de IA', async () => {
  google.projects.nuevo = { name: 'Tienda nueva', checks: READY, tested: true };
  const ready = vi.fn();
  mount({ onReady: ready });
  await pick('nuevo');
  expect(await screen.findByText(PROJECT_READY)).toBeVisible();
  expect(google.active).toBe('nuevo');
  await pick('actual');
  await waitFor(() => expect(google.active).toBe('actual'));
  await pick('nuevo');
  await waitFor(() => expect(google.active).toBe('nuevo'));
  expect(google.posts).toEqual(['nuevo', 'actual', 'nuevo'].map(projectId => ({ requestId: expect.stringMatching(UUID), mode: 'existing', projectId, configurationApproved: true })));
  expect(new Set(google.posts.map(body => body.requestId)).size).toBe(3);
  expect(ready).toHaveBeenCalledTimes(3);
  expect(screen.queryByRole('checkbox')).not.toBeInTheDocument();
});
