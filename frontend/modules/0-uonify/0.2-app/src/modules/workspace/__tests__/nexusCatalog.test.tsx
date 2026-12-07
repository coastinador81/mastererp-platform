import { fireEvent, render, screen, within } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { api } from '@/shared/api/client';
import { LiveNexus } from '../components/LiveNexus';
import { useGoogleOptions, useGooglePreferences } from '../hooks/googlePreferences';
import { useMastererp } from '@/modules/erp';
vi.mock('@/shared/api/config', () => ({ USE_MOCKS: false, API_BASE: '/api' }));
vi.mock('@/modules/auth', () => ({ currentAccountEmail: () => 'owner@example.test', useSession: () => ({ user: { email: 'owner@example.test' } }) }));
afterEach(() => vi.restoreAllMocks());
const mount = () => render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><LiveNexus /></QueryClientProvider>);

it('filtra por búsqueda y conexión real, y Amazon sin configurar se solicita sin simular conexión', async () => {
  window.localStorage.clear();
  vi.spyOn(api, 'get').mockResolvedValue({ googleCloud: 'connected', drive: 'disconnected', projectReady: true });
  mount();
  await screen.findByText('Google Cloud');
  expect(screen.queryByText(/próximo|preparación/i)).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: /Conectadas/ }));
  expect(screen.getByText('Google Cloud')).toBeInTheDocument();
  expect(screen.queryByText('Google Drive')).not.toBeInTheDocument();
  expect(screen.queryByText('WhatsApp Business')).not.toBeInTheDocument();
  fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'inexistente' } });
  expect(screen.getByText('No encontramos esa conexión')).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Ver todas las conexiones' }));
  fireEvent.click(screen.getByRole('button', { name: 'Activar Amazon Seller Central' }));
  const dialog = screen.getByRole('dialog');
  expect(within(dialog).queryByRole('button', { name: /Conectar/ })).not.toBeInTheDocument();
  expect(within(dialog).getByRole('button', { name: 'Solicitar activación de Amazon Seller Central' })).toBeInTheDocument();
  fireEvent.click(within(dialog).getByRole('button', { name: 'Cerrar' }));
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
});

it('muestra el catálogo por plataforma, incluidos envíos y pagos, y registra la solicitud de activación', async () => {
  window.localStorage.clear();
  vi.spyOn(api, 'get').mockResolvedValue({ googleCloud: 'disconnected', drive: 'disconnected', projectReady: false });
  mount();
  await screen.findByText('Google Cloud');
  for (const platform of ['Meta', 'Microsoft', 'Google', 'OpenAI', 'AWS', 'Métodos de envío', 'Proveedores de pago', 'Integraciones personalizadas']) expect(screen.getByRole('heading', { name: platform })).toBeInTheDocument();
  for (const connector of ['CTT Expresso', 'DHL Express', 'DPD', 'MRW', 'GLS', 'Stripe', 'PayPal']) expect(screen.getByRole('button', { name: `Activar ${connector}` })).toBeInTheDocument();
  for (const method of ['Klarna', 'MB WAY', 'Payshop']) expect(screen.queryByRole('button', { name: `Activar ${method}` })).not.toBeInTheDocument();
  expect(screen.getAllByRole('button', { name: /^Activar / })).toHaveLength(32);
  fireEvent.click(screen.getByRole('button', { name: 'Activar WhatsApp Business' }));
  const dialog = screen.getByRole('dialog');
  expect(within(dialog).getByText('Qué podrá hacer Uony')).toBeInTheDocument();
  expect(within(dialog).getByText('Permisos que se solicitarán')).toBeInTheDocument();
  fireEvent.click(within(dialog).getByRole('button', { name: 'Solicitar activación de WhatsApp Business' }));
  expect(within(dialog).getByRole('status')).toHaveTextContent('Solicitud registrada. Activaremos esta conexión en tu espacio y te avisaremos.');
  fireEvent.click(within(dialog).getByRole('button', { name: 'Cerrar' }));
  expect(screen.getByText('Activación solicitada')).toBeInTheDocument();
  expect(screen.queryByText('Conectado')).not.toBeInTheDocument();
  expect(window.localStorage.getItem('uonify.nexus.requested')).toContain('meta-whatsapp');
});

it.each(['Stripe', 'PayPal'])('abre el flujo existente de %s sin solicitar una activación ficticia', async name => {
  useMastererp.setState(state => ({ ...state, context: { permissions: ['uonify.connections.manage'] } as never }));
  vi.spyOn(api, 'get').mockResolvedValue({ googleCloud: 'disconnected', drive: 'disconnected', projectReady: false });
  mount();
  fireEvent.click(await screen.findByRole('button', { name: `Activar ${name}` }));
  const dialog = screen.getByRole('dialog');
  expect(within(dialog).getByRole('link', { name: `Gestionar ${name} en NEXUS` })).toHaveAttribute('href', 'https://nexus-dev.uonify.com/#/payments');
  expect(within(dialog).queryByRole('textbox')).not.toBeInTheDocument();
  expect(within(dialog).queryByRole('button', { name: /Solicitar activación/ })).not.toBeInTheDocument();
});

it('no ofrece administrar PayPal cuando el rol no lo permite', async () => {
  useMastererp.setState(state => ({ ...state, context: { permissions: [] } as never }));
  vi.spyOn(api, 'get').mockResolvedValue({ googleCloud: 'disconnected', drive: 'disconnected', projectReady: false });
  mount();
  fireEvent.click(await screen.findByRole('button', {name: 'Activar PayPal'}));
  expect(within(screen.getByRole('dialog')).queryByRole('link')).not.toBeInTheDocument();
});

it('abre la gestión real de Drive y exige confirmar para desconectar', async () => {
  let connected = true;
  vi.spyOn(api, 'get').mockImplementation(async path => path === '/uony/services'
    ? { googleCloud: 'disconnected', drive: connected ? 'connected' : 'disconnected', projectReady: false } as never
    : { connection: { status: connected ? 'connected' : 'disconnected', email: 'owner@example.test' }, available: true, accessAllowed: true } as never);
  const remove = vi.spyOn(api, 'delete').mockImplementation(async () => { connected = false; return {} as never; });
  mount();
  fireEvent.click(await screen.findByRole('button', { name: 'Gestionar Google Drive' }));
  const dialog = screen.getByRole('dialog');
  fireEvent.click(await within(dialog).findByRole('button', { name: 'Desconectar Google Drive' }));
  expect(remove).not.toHaveBeenCalled();
  fireEvent.click(within(dialog).getByRole('button', { name: 'Mantener conexión' }));
  expect(remove).not.toHaveBeenCalled();
  fireEvent.click(within(dialog).getByRole('button', { name: 'Desconectar Google Drive' }));
  fireEvent.click(within(dialog).getByRole('button', { name: 'Confirmar desconexión' }));
  expect(await within(dialog).findByRole('button', { name: 'Conectar Google Drive' })).toBeInTheDocument();
  expect(remove).toHaveBeenCalledWith('/connections/google-drive', { signal: expect.any(AbortSignal) });
});

it('actualiza los modelos del chat al revisar las conexiones sin recargar la página', async () => {
  let ready = false;
  useGooglePreferences.setState({ account: null, data: null, saving: false });
  vi.spyOn(api, 'get').mockImplementation(async path => path === '/uony/options'
    ? { models: ready ? [{ id: 'gemini-3.5-flash', label: 'Flash disponible' }] : [], preferences: { model: 'auto', effort: 'medium' } } as never
    : { googleCloud: ready ? 'connected' : 'disconnected', drive: 'disconnected', projectReady: ready } as never);
  function ModelStatus() {
    const { data } = useGoogleOptions();
    return <output>{data?.models[0]?.label ?? 'Sin modelos'}</output>;
  }
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><LiveNexus /><ModelStatus /></QueryClientProvider>);
  await screen.findByText('Google Cloud');
  expect(screen.getByText('Sin modelos')).toBeInTheDocument();
  ready = true;
  fireEvent.click(screen.getByRole('button', { name: 'Actualizar conexiones' }));
  expect(await screen.findByText('Flash disponible')).toBeInTheDocument();
});

const vendorSetup = { httpsReady: true, applicationReady: true, credentialsReady: true, loginUri: 'https://oauth.example.test/integrations/amazon/login', redirectUri: 'https://oauth.example.test/integrations/amazon/callback' };

it('Amazon Vendor Central se solicita sin acceso y abre su conexión real, de solo lectura, cuando la cuenta lo tiene', async () => {
  window.localStorage.clear();
  let available = false;
  vi.spyOn(api, 'get').mockImplementation(async path => path === '/connections/amazon-vendor'
    ? { connection: { status: 'disconnected' }, available, accessAllowed: true, setup: vendorSetup } as never
    : { googleCloud: 'disconnected', drive: 'disconnected', projectReady: false } as never);
  mount();
  fireEvent.click(await screen.findByRole('button', { name: 'Activar Amazon Vendor Central' }));
  const request = screen.getByRole('dialog');
  expect(within(request).getByRole('button', { name: 'Solicitar activación de Amazon Vendor Central' })).toBeInTheDocument();
  expect(within(request).queryByRole('button', { name: /Conectar/ })).not.toBeInTheDocument();
  available = true;
  fireEvent.click(within(request).getByRole('button', { name: 'Cerrar' }));
  fireEvent.click(await screen.findByRole('button', { name: 'Configurar Amazon Vendor Central' }));
  const dialog = screen.getByRole('dialog');
  expect(await within(dialog).findByRole('button', { name: 'Conectar Amazon Vendor' })).toBeEnabled();
  expect(within(dialog).getByText('Autoriza tu cuenta de proveedor para consultar tu catálogo de Amazon desde Uonify.')).toBeInTheDocument();
  expect(within(dialog).getByText('Es una conexión de solo lectura: Uonify no publica ni cambia nada en Amazon.')).toBeInTheDocument();
  expect(within(dialog).queryByRole('button', { name: /Solicitar activación/ })).not.toBeInTheDocument();
});

it('Amazon Vendor Central conectado cuenta entre las conexiones y se gestiona sin enseñar identificadores de Amazon', async () => {
  vi.spyOn(api, 'get').mockImplementation(async path => path === '/connections/amazon-vendor'
    ? { connection: { status: 'connected', connectedAt: '2026-12-07T10:30:00+00:00' }, available: true, accessAllowed: true, setup: vendorSetup } as never
    : { googleCloud: 'disconnected', drive: 'disconnected', projectReady: false } as never);
  mount();
  fireEvent.click(await screen.findByRole('button', { name: 'Gestionar Amazon Vendor Central' }));
  const dialog = screen.getByRole('dialog');
  expect(await within(dialog).findByText('Conectada desde')).toBeInTheDocument();
  expect(within(dialog).getByText('7 de diciembre de 2026')).toBeInTheDocument();
  expect(within(dialog).getByRole('button', { name: 'Desconectar Amazon Vendor' })).toBeEnabled();
  expect(within(dialog).queryByText(/Cuenta de vendedor/)).not.toBeInTheDocument();
  fireEvent.click(within(dialog).getByRole('button', { name: 'Cerrar' }));
  fireEvent.click(screen.getByRole('button', { name: /Conectadas/ }));
  expect(await screen.findByText('Amazon Vendor Central')).toBeInTheDocument();
  expect(screen.queryByText('Amazon Seller Central')).not.toBeInTheDocument();
});
