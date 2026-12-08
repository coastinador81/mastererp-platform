import { act, cleanup, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { api } from '@/shared/api/client';
import { AmazonConnectionSettings } from '../components/AmazonConnectionSettings';
import { AmazonConversationConnection } from '../components/AmazonConversationConnection';
import { AmazonVendorConnectionSettings } from '../components/AmazonVendorConnectionSettings';
import { AmazonVendorConversationConnection } from '../components/AmazonVendorConversationConnection';
import { AMAZON_WINDOW_BUSY } from '../hooks/useAmazonWindow';
import { AMAZON_REPLACED, amazonFlowError } from '../model/authorization';

const seller = '/connections/amazon';
const vendor = '/connections/amazon-vendor';
const flowId = 'a'.repeat(64);
const loginUri = 'https://oauth.example.test/integrations/amazon/login';
const authUrl = `${loginUri}?launch=${'A'.repeat(64)}`;
const account = 'owner@example.test';
const setup = { httpsReady: true, applicationReady: true, credentialsReady: true, loginUri, redirectUri: 'https://oauth.example.test/integrations/amazon/callback' };
const server = { seller: false, vendor: false, flow: { status: 'pending' } as object };
const connection = (connected: boolean, extra: object) => ({ connection: connected ? { status: 'connected', ...extra } : { status: 'disconnected' }, available: true, accessAllowed: true, setup });
function popup() {
  const child = { opener: window, document: { title: '', body: { textContent: '' } }, location: { replace: vi.fn() }, focus: vi.fn(), close: vi.fn(), closed: false };
  vi.mocked(window.open).mockReturnValue(child as unknown as Window);
  return child;
}
function mount(content: React.ReactNode) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } });
  return { client, ...render(<QueryClientProvider client={client}>{content}</QueryClientProvider>) };
}
beforeEach(() => {
  Object.assign(server, { seller: false, vendor: false, flow: { status: 'pending' } });
  vi.spyOn(window, 'open').mockReturnValue(null);
  vi.spyOn(window, 'focus').mockImplementation(() => undefined);
  vi.spyOn(api, 'get').mockImplementation(async path => (path === seller ? connection(server.seller, { sellerId: 'SELLER-OWNER' })
    : path === vendor ? connection(server.vendor, { connectedAt: '2026-12-07T10:30:00+00:00' }) : server.flow) as never);
  vi.spyOn(api, 'post').mockResolvedValue({ authUrl, flowId });
  vi.spyOn(api, 'delete').mockResolvedValue({ cancelled: true });
});
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

it('con una autorización de Amazon en curso, la otra tarjeta no deja empezar otra y lo dice; al cancelarla, vuelve a dejar', async () => {
  popup();
  mount(<><AmazonConversationConnection account={account} /><AmazonVendorConversationConnection account={account} /></>);
  await userEvent.click(await screen.findByRole('button', { name: 'Conectar Amazon' }));
  await userEvent.click(screen.getByRole('button', { name: 'Conectar Amazon Vendor' }));
  const sellerDetails = within(screen.getByRole('region', { name: 'Permisos de Amazon Seller Central' }));
  const vendorDetails = within(screen.getByRole('region', { name: 'Permisos de Amazon Vendor Central' }));
  const connectVendor = await vendorDetails.findByRole('button', { name: 'Conectar Amazon Vendor' });
  expect(connectVendor).toBeEnabled();
  await userEvent.click(await sellerDetails.findByRole('button', { name: 'Conectar Amazon' }));
  expect(await sellerDetails.findByText(/Completa la autorización en la ventana de Amazon/)).toBeInTheDocument();
  expect(connectVendor).toBeDisabled();
  expect(connectVendor).toHaveAccessibleDescription(AMAZON_WINDOW_BUSY);
  await userEvent.click(connectVendor);
  expect(api.post).toHaveBeenCalledTimes(1);
  expect(api.post).toHaveBeenCalledWith(`${seller}/start`, {}, expect.anything());
  expect(window.open).toHaveBeenCalledTimes(1);
  await userEvent.click(sellerDetails.getByRole('button', { name: 'Cancelar conexión' }));
  expect(await sellerDetails.findByText('Conexión cancelada. Puedes volver a conectar Amazon desde esta conversación.')).toBeInTheDocument();
  expect(connectVendor).toBeEnabled();
  expect(vendorDetails.queryByText(AMAZON_WINDOW_BUSY)).not.toBeInTheDocument();
  // Y al revés: con la de proveedor en curso, la de vendedor espera.
  await userEvent.click(connectVendor);
  expect(api.post).toHaveBeenLastCalledWith(`${vendor}/start`, {}, expect.anything());
  expect(await sellerDetails.findByRole('button', { name: 'Conectar Amazon' })).toBeDisabled();
});

it('una tarjeta que desaparece con su autorización en curso deja libre la otra', async () => {
  popup();
  const view = mount(<><AmazonConnectionSettings account={account} /><AmazonVendorConnectionSettings account={account} /></>);
  await userEvent.click(await screen.findByRole('button', { name: 'Conectar Amazon' }));
  expect(await screen.findByRole('button', { name: 'Conectar Amazon Vendor' })).toBeDisabled();
  view.rerender(<QueryClientProvider client={view.client}><AmazonVendorConnectionSettings account={account} /></QueryClientProvider>);
  expect(await screen.findByRole('button', { name: 'Conectar Amazon Vendor' })).toBeEnabled();
});

it('si otra conexión de Amazon sustituye a la de vendedor, lo dice con su propio mensaje y deja reintentar', async () => {
  popup();
  server.flow = { status: 'error', error: 'replaced' };
  mount(<AmazonConnectionSettings account={account} />);
  await userEvent.click(await screen.findByRole('button', { name: 'Conectar Amazon' }));
  expect(await screen.findByText(AMAZON_REPLACED)).toBeInTheDocument();
  expect(screen.queryByText(/No se ha completado la autorización|Has cancelado/)).not.toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Conectar Amazon' })).toBeEnabled();
  expect(amazonFlowError('cancelled')).toBe('La conexión se ha cancelado. Puedes volver a conectar Amazon cuando quieras.');
});

it.each([
  { name: 'Seller', base: seller, key: 'seller' as const, panel: <AmazonConnectionSettings account={account} />, connect: 'Conectar Amazon', disconnect: 'Desconectar Amazon', question: /¿Desconectar Amazon de Uonify\?/, query: 'amazon-connection' },
  { name: 'Vendor', base: vendor, key: 'vendor' as const, panel: <AmazonVendorConnectionSettings account={account} />, connect: 'Conectar Amazon Vendor', disconnect: 'Desconectar Amazon Vendor', question: /¿Desconectar Amazon Vendor Central de Uonify\?/, query: 'amazon-vendor-connection' },
])('$name: la pregunta de desconexión no sobrevive a un cambio de estado ni tapa el aviso al reconectar', async ({ key, panel, connect, disconnect, question, query }) => {
  popup();
  server[key] = true;
  const { client } = mount(panel);
  await userEvent.click(await screen.findByRole('button', { name: disconnect }));
  expect(screen.getByText(question)).toBeInTheDocument();
  // La conexión se pierde por otro lado (otra pestaña, otro dispositivo) con la pregunta abierta.
  server[key] = false;
  await act(() => client.invalidateQueries({ queryKey: [query, account] }));
  expect(await screen.findByRole('button', { name: connect })).toBeEnabled();
  expect(screen.queryByText(question)).not.toBeInTheDocument();
  server.flow = { status: 'success' };
  vi.mocked(api.get).mockImplementation(async path => {
    if (path === seller) return connection(server.seller, { sellerId: 'SELLER-OWNER' }) as never;
    if (path === vendor) return connection(server.vendor, { connectedAt: '2026-12-07T10:30:00+00:00' }) as never;
    server[key] = true;
    return server.flow as never;
  });
  await userEvent.click(screen.getByRole('button', { name: connect }));
  expect(await screen.findByText('Amazon se ha conectado. Seguimos en Nexus.')).toBeInTheDocument();
  expect(screen.queryByText(question)).not.toBeInTheDocument();
  expect(screen.getByRole('button', { name: disconnect })).toBeEnabled();
  expect(screen.queryByRole('button', { name: 'Confirmar desconexión' })).not.toBeInTheDocument();
});
