import { cleanup, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { api, ApiError } from '@/shared/api/client';
import { AmazonVendorConversationConnection } from '../components/AmazonVendorConversationConnection';
import type { AmazonVendorState } from '../api/amazonVendorApi';
import { AMAZON_REPLACED } from '../model/authorization';
import { AMAZON_VENDOR_READY, AMAZON_VENDOR_UNAVAILABLE, amazonVendorFlowError, connectedSince } from '../model/vendor';

const base = '/connections/amazon-vendor';
const flowId = 'a'.repeat(64);
const loginUri = 'https://oauth.example.test/integrations/amazon/login';
const authUrl = `${loginUri}?launch=${'A'.repeat(64)}`;
const account = 'owner@example.test';
function connection(connected = false, available = true): AmazonVendorState {
  return {
    connection: connected ? { status: 'connected', connectedAt: '2026-12-07T10:30:00+00:00' } : { status: 'disconnected' },
    available, accessAllowed: true,
    setup: { httpsReady: true, applicationReady: true, credentialsReady: true, loginUri, redirectUri: 'https://oauth.example.test/integrations/amazon/callback' },
  };
}
function mount() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } });
  const view = (email: string) => <QueryClientProvider client={client}><AmazonVendorConversationConnection account={email} /></QueryClientProvider>;
  const result = render(view(account));
  return { ...result, switchAccount: (email: string) => result.rerender(view(email)) };
}
function popup() {
  const child = { opener: window, document: { title: '', body: { textContent: '' } }, location: { replace: vi.fn() }, focus: vi.fn(), close: vi.fn(), closed: false };
  vi.mocked(window.open).mockReturnValue(child as unknown as Window);
  return child;
}
async function openDetails(connected = false) {
  await userEvent.click(await screen.findByRole('button', { name: connected ? 'Gestionar conexión' : 'Conectar Amazon Vendor' }));
  return within(screen.getByRole('region', { name: 'Permisos de Amazon Vendor Central' }));
}
const flowAnswers = (answer: object) => vi.mocked(api.get).mockImplementation(async path => (path === base ? connection() : answer) as never);
beforeEach(() => {
  vi.spyOn(window, 'open').mockReturnValue(null);
  vi.spyOn(window, 'focus').mockImplementation(() => undefined);
  vi.spyOn(api, 'get').mockResolvedValue(connection());
  vi.spyOn(api, 'post').mockResolvedValue({ authUrl, flowId });
  vi.spyOn(api, 'delete').mockResolvedValue({ connection: { status: 'disconnected' }, amazonRevocationRequired: true });
});
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

it('presenta la conexión de proveedor como solo lectura, sin iniciar nada ni salir del chat', async () => {
  const original = window.location.href;
  mount();
  expect(await screen.findByRole('heading', { name: 'Amazon Vendor Central' })).toBeVisible();
  expect(screen.getByText('Conecta tu cuenta de proveedor de Amazon. La conversación permanece aquí.')).toBeVisible();
  const details = await openDetails();
  expect(await details.findByText(account)).toBeInTheDocument();
  expect(details.getByText('Permiso que autorizas')).toBeInTheDocument();
  expect(details.getByText('Consultar el catálogo de los productos que vendes a Amazon como proveedor.')).toBeInTheDocument();
  expect(details.getByText('Es una conexión de solo lectura: Uonify no publica ni cambia nada en Amazon.')).toBeInTheDocument();
  expect(details.queryByText(/publicaciones|Seller Central|Cuenta de vendedor/)).not.toBeInTheDocument();
  expect(screen.queryByRole('link')).not.toBeInTheDocument();
  expect(window.location.href).toBe(original);
  expect(api.get).toHaveBeenCalledWith(base, expect.anything());
  expect(api.post).not.toHaveBeenCalled();
  await userEvent.click(screen.getByRole('button', { name: 'Cerrar configuración de Amazon Vendor Central' }));
  await waitFor(() => expect(screen.getByRole('button', { name: 'Conectar Amazon Vendor' })).toHaveFocus());
});

it('al conectar dice «Listo» y se recoge; todo va por las rutas de proveedor', async () => {
  const child = popup();
  let connected = false;
  vi.mocked(api.get).mockImplementation(async path => {
    if (path === base) return connection(connected) as never;
    if (path === `${base}/flows/${flowId}`) { connected = true; return { status: 'success' } as never; }
    throw new Error(`Ruta no esperada: ${path}`);
  });
  mount();
  const details = await openDetails();
  await userEvent.click(details.getByRole('button', { name: 'Conectar Amazon Vendor' }));
  expect(api.post).toHaveBeenCalledWith(`${base}/start`, {}, expect.anything());
  expect(screen.getByRole('button', { name: 'Cerrar configuración de Amazon Vendor Central' })).toBeDisabled();
  expect(child.document.body.textContent).toMatch(/Tu trabajo permanece en esta conversación/);
  expect(await screen.findByText(AMAZON_VENDOR_READY)).toBeVisible();
  expect(screen.getByText('Conectado')).toBeVisible();
  expect(screen.queryByRole('region', { name: 'Permisos de Amazon Vendor Central' })).not.toBeInTheDocument();
  expect(child.close).toHaveBeenCalled();
  await waitFor(() => expect(screen.getByRole('button', { name: 'Gestionar conexión' })).toHaveFocus());
  // Al volver a abrirla enseña desde cuándo está conectada y nunca un identificador de Amazon.
  const again = await openDetails(true);
  expect(again.getByText('Conectada desde')).toBeInTheDocument();
  expect(again.getByText('7 de diciembre de 2026')).toBeInTheDocument();
  expect(again.getByRole('button', { name: 'Desconectar Amazon Vendor' })).toBeEnabled();
  expect(screen.queryByText(AMAZON_VENDOR_READY)).not.toBeInTheDocument();
});

it.each([
  ['vendor_changed', 'Ya tienes conectada otra cuenta de proveedor. Desconéctala aquí antes de conectar una distinta.'],
  ['vendor_conflict', 'Esa cuenta de proveedor ya está conectada a otra cuenta de Uonify. Desconéctala allí o entra en Amazon con otra cuenta de proveedor.'],
  ['denied', 'No has concedido el permiso de Amazon. Puedes volver a intentarlo cuando quieras.'],
  ['replaced', AMAZON_REPLACED],
  ['cancelled', 'La conexión se ha cancelado. Puedes volver a conectar Amazon Vendor Central cuando quieras.'],
])('si Amazon responde «%s» lo explica en llano y deja reintentar', async (error, text) => {
  popup();
  flowAnswers({ status: 'error', error });
  mount();
  const details = await openDetails();
  await userEvent.click(details.getByRole('button', { name: 'Conectar Amazon Vendor' }));
  expect(await details.findByText(text)).toBeInTheDocument();
  expect(screen.getByText('Sin conectar')).toBeInTheDocument();
  expect(screen.queryByText(AMAZON_VENDOR_READY)).not.toBeInTheDocument();
  expect(details.getByRole('button', { name: 'Conectar Amazon Vendor' })).toBeEnabled();
});

it('si el servidor no deja conectar, ofrece «Conectar Amazon Vendor» igual y al pulsarlo lo explica, sin solicitudes', async () => {
  vi.mocked(api.get).mockResolvedValue(connection(false, false));
  mount();
  const details = await openDetails();
  const button = await details.findByRole('button', { name: 'Conectar Amazon Vendor' });
  expect(button).toBeEnabled();
  expect(details.queryByText(/Configuración pendiente|Solicitar activación/)).not.toBeInTheDocument();
  await userEvent.click(button);
  expect(details.getByText(AMAZON_VENDOR_UNAVAILABLE)).toBeInTheDocument();
  expect(window.open).not.toHaveBeenCalled();
  expect(api.post).not.toHaveBeenCalled();
});

it('cancelar un permiso pendiente cancela solo ese flujo de proveedor', async () => {
  const child = popup();
  flowAnswers({ status: 'pending' });
  mount();
  const details = await openDetails();
  await userEvent.click(details.getByRole('button', { name: 'Conectar Amazon Vendor' }));
  await userEvent.click(details.getByRole('button', { name: 'Cancelar conexión' }));
  expect(await details.findByText('Conexión cancelada. Puedes volver a conectar Amazon desde esta conversación.')).toBeInTheDocument();
  expect(api.delete).toHaveBeenCalledWith(`${base}/flows/${flowId}`, expect.anything());
  expect(api.delete).not.toHaveBeenCalledWith(base);
  expect(child.close).toHaveBeenCalled();
});

it('desconectar exige confirmación, conserva la conexión si falla y recuerda retirar el permiso en Vendor Central', async () => {
  let connected = true;
  vi.mocked(api.get).mockImplementation(async () => connection(connected) as never);
  vi.mocked(api.delete).mockRejectedValueOnce(new ApiError(503, { message: 'No se ha podido desconectar Amazon.' }));
  mount();
  const details = await openDetails(true);
  await userEvent.click(details.getByRole('button', { name: 'Desconectar Amazon Vendor' }));
  expect(details.getByText('¿Desconectar Amazon Vendor Central de Uonify? Tu trabajo se conserva. Esta acción no retira el permiso en Vendor Central.')).toBeInTheDocument();
  await userEvent.click(details.getByRole('button', { name: 'Mantener conexión' }));
  expect(api.delete).not.toHaveBeenCalled();
  await userEvent.click(details.getByRole('button', { name: 'Desconectar Amazon Vendor' }));
  await userEvent.click(details.getByRole('button', { name: 'Confirmar desconexión' }));
  expect(await details.findByText('No se ha podido desconectar Amazon.')).toBeInTheDocument();
  expect(details.getByText('Conectada desde')).toBeInTheDocument();
  vi.mocked(api.delete).mockImplementation(async () => { connected = false; return {} as never; });
  await userEvent.click(details.getByRole('button', { name: 'Confirmar desconexión' }));
  expect(await details.findByText('Amazon Vendor Central se ha desconectado de Uonify. Para retirar también el permiso, entra en Vendor Central › Gestionar aplicaciones.')).toBeInTheDocument();
  expect(details.getByRole('button', { name: 'Conectar Amazon Vendor' })).toBeInTheDocument();
  expect(api.delete).toHaveBeenLastCalledWith(base);
});

it('cambiar de cuenta cancela la autorización pendiente y no arrastra nada de la anterior', async () => {
  const child = popup();
  flowAnswers({ status: 'pending' });
  const view = mount();
  const details = await openDetails();
  await userEvent.click(details.getByRole('button', { name: 'Conectar Amazon Vendor' }));
  view.switchAccount('next@example.test');
  await waitFor(() => expect(api.delete).toHaveBeenCalledWith(`${base}/flows/${flowId}`, expect.anything()));
  expect(child.close).toHaveBeenCalled();
  expect(screen.queryByText(account)).not.toBeInTheDocument();
  expect(screen.queryByText(/Completa la autorización/)).not.toBeInTheDocument();
  const next = await openDetails();
  expect(await next.findByText('next@example.test')).toBeInTheDocument();
});

it('traduce los motivos de Amazon y la fecha de conexión', () => {
  expect(amazonVendorFlowError('session_or_subscription')).toBe('Revisa tu sesión y tu suscripción de Uonify, y vuelve a conectar Amazon Vendor Central.');
  expect(amazonVendorFlowError('amazon_unavailable')).toBe('Amazon no responde ahora. Tu trabajo sigue en Uonify; vuelve a intentarlo en unos minutos.');
  expect(amazonVendorFlowError('expired')).toBe('La autorización ha caducado. Vuelve a conectar Amazon Vendor Central para empezar de nuevo.');
  // Una cancelación que llega de fuera nunca se atribuye al cliente.
  expect(amazonVendorFlowError('cancelled')).not.toMatch(/Has cancelado/);
  expect(amazonVendorFlowError('replaced')).toBe('Otra conexión de Amazon que has iniciado ha sustituido a esta. Puedes volver a conectar cuando quieras.');
  expect(amazonVendorFlowError('invalid_response')).toBe('No se ha completado la autorización de Amazon. Tu trabajo sigue en Uonify; puedes volver a intentarlo.');
  expect(connectedSince('2026-12-07T10:30:00+00:00')).toBe('7 de diciembre de 2026');
  expect(connectedSince(undefined)).toBe('');
  expect(connectedSince('no es una fecha')).toBe('');
});
