import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { api, ApiError } from '@/shared/api/client';
import { GoogleCloudConnection } from '../components/GoogleCloudConnection';
import { CONNECTION_READY, type ProjectChecks } from '../model/projectChecks';

vi.mock('@/modules/auth', () => ({ currentAccountEmail: () => 'owner@example.test' }));

const READY: ProjectChecks = { billing: 'enabled', vertex: 'enabled', permissions: 'enabled', credits: 'unverified', ready: true };
const flowId = 'a'.repeat(64);
/** Lo que guarda el servidor: el estado puede quedarse antiguo aunque el permiso ya no valga. */
let google: { status: string; projectId: string | null; checks: ProjectChecks | null; permission: boolean; nextChecks: ProjectChecks; saved: unknown[]; listed: number };
const expired = () => new ApiError(409, { error: 'reauthorize', message: 'Google necesita que vuelvas a autorizar esta conexión.' });
const refuse = () => { google.status = 'reauthorize'; return expired(); };

beforeEach(() => {
  google = { status: 'connected', projectId: 'customer-project', checks: READY, permission: true, nextChecks: READY, saved: [], listed: 0 };
  vi.spyOn(window, 'focus').mockImplementation(() => undefined);
  vi.spyOn(window, 'open').mockReturnValue({ opener: window, document: { title: '', body: { textContent: '' } }, location: { replace: vi.fn() }, focus: vi.fn(), close: vi.fn(), closed: false } as unknown as Window);
  vi.spyOn(api, 'get').mockImplementation(async path => {
    if (path === '/connections/google-cloud') return { connection: { status: google.status, email: 'owner@example.test', projectId: google.projectId, projectName: google.projectId ? 'Mi proyecto' : null, checks: google.checks }, available: true, accessAllowed: true } as never;
    if (path === '/connections/google-cloud/projects') {
      google.listed += 1;
      if (!google.permission) throw refuse();
      return { projects: [{ id: 'customer-project', name: 'Mi proyecto' }] } as never;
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

function mount(props: { onReady?: () => void; checkPermission?: boolean } = {}) {
  const cache = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={cache}><GoogleCloudConnection account="owner@example.test" {...props} /></QueryClientProvider>);
}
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
