import { act, fireEvent, render, screen, within } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { api } from '@/shared/api/client';
import * as apiClient from '@/shared/api/client';
import { LiveNexus } from '../components/LiveNexus';
import { useGoogleOptions, useGooglePreferences } from '../hooks/googlePreferences';
import { useMastererp } from '@/modules/erp';
vi.mock('@/shared/api/config', () => ({ USE_MOCKS: false, API_BASE: '/api' }));
vi.mock('@/modules/auth', () => ({ currentAccountEmail: () => 'owner@example.test', useSession: () => ({ user: { email: 'owner@example.test' } }) }));
afterEach(() => vi.restoreAllMocks());
const mount = () => render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><LiveNexus /></QueryClientProvider>);

const UNAVAILABLE = /todavía no se puede conectar desde tu cuenta\. Falta que Uonify termine de prepararlo; no tienes que hacer nada\./;
const amazonOff = { connection: { status: 'disconnected' }, available: false, accessAllowed: true, setup: { httpsReady: false, applicationReady: false, credentialsReady: false, loginUri: null, redirectUri: null } };

it('filtra por búsqueda y conexión real, y Amazon sin configurar ofrece «Conectar» y lo explica al pulsarlo, sin solicitudes', async () => {
  window.localStorage.clear();
  vi.spyOn(api, 'get').mockImplementation(async path => (path === '/connections/amazon' ? amazonOff : { googleCloud: 'connected', drive: 'disconnected', projectReady: true }) as never);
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
  fireEvent.click(await screen.findByRole('button', { name: 'Conectar Amazon Seller Central' }));
  const dialog = screen.getByRole('dialog');
  expect(within(dialog).queryByRole('button', { name: /Solicitar activación/ })).not.toBeInTheDocument();
  expect(within(dialog).queryByText(UNAVAILABLE)).not.toBeInTheDocument();
  fireEvent.click(await within(dialog).findByRole('button', { name: 'Conectar Amazon' }));
  expect(within(dialog).getByText(UNAVAILABLE)).toHaveTextContent(/^Amazon Seller Central todavía/);
  fireEvent.click(within(dialog).getByRole('button', { name: 'Cerrar' }));
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  expect(screen.queryByText('Activación solicitada')).not.toBeInTheDocument();
  expect(window.localStorage.getItem('uonify.nexus.requested')).toBeNull();
});

it('muestra el catálogo por plataforma, incluidos envíos y pagos; un conector sin conexión propia ofrece «Conectar» y lo explica, sin guardar nada', async () => {
  window.localStorage.clear();
  vi.spyOn(api, 'get').mockResolvedValue({ googleCloud: 'disconnected', drive: 'disconnected', projectReady: false });
  mount();
  await screen.findByText('Google Cloud');
  for (const platform of ['Meta', 'Microsoft', 'Google', 'OpenAI', 'AWS', 'Métodos de envío', 'Proveedores de pago', 'Integraciones personalizadas']) expect(screen.getByRole('heading', { name: platform })).toBeInTheDocument();
  for (const connector of ['CTT Expresso', 'DHL Express', 'DPD', 'MRW', 'GLS', 'Stripe', 'PayPal']) expect(screen.getByRole('button', { name: `Conectar ${connector}` })).toBeInTheDocument();
  for (const method of ['Klarna', 'MB WAY', 'Payshop']) expect(screen.queryByRole('button', { name: `Conectar ${method}` })).not.toBeInTheDocument();
  expect(screen.queryByRole('button', { name: /^(Activar|Ver solicitud de) / })).not.toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Conectar ElevenLabs' })).toBeInTheDocument();
  expect(screen.getAllByRole('button', { name: /^Conectar / })).toHaveLength(41); // 18-12-2026: + ElevenLabs (voces y música de Estudio).
  fireEvent.click(screen.getByRole('button', { name: 'Conectar WhatsApp Business' }));
  const dialog = screen.getByRole('dialog');
  expect(within(dialog).getByText('Qué podrá hacer Uony')).toBeInTheDocument();
  expect(within(dialog).getByText('Permisos que se solicitarán')).toBeInTheDocument();
  expect(within(dialog).queryByRole('button', { name: /Solicitar activación/ })).not.toBeInTheDocument();
  expect(within(dialog).queryByRole('status')).not.toBeInTheDocument();
  fireEvent.click(within(dialog).getByRole('button', { name: 'Conectar WhatsApp Business' }));
  expect(within(dialog).getByRole('status')).toHaveTextContent('WhatsApp Business todavía no se puede conectar desde tu cuenta. Falta que Uonify termine de prepararlo; no tienes que hacer nada. Vuelve a intentarlo más adelante.');
  fireEvent.click(within(dialog).getByRole('button', { name: 'Cerrar' }));
  // Al abrir otro conector no arrastra la explicación del anterior.
  fireEvent.click(screen.getByRole('button', { name: 'Conectar Messenger' }));
  expect(within(screen.getByRole('dialog')).queryByRole('status')).not.toBeInTheDocument();
  fireEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Cerrar' }));
  expect(screen.queryByText(/Activación solicitada|Solicitud registrada/)).not.toBeInTheDocument();
  expect(screen.queryByText('Conectado')).not.toBeInTheDocument();
  expect(window.localStorage.getItem('uonify.nexus.requested')).toBeNull();
});

it.each(['Stripe', 'PayPal'])('abre el flujo existente de %s sin solicitar una activación ficticia', async name => {
  useMastererp.setState(state => ({ ...state, status: 'connected', tenant: 'tenant', company: 'company', context: { permissions: ['uonify.connections.manage'] } as never }));
  vi.spyOn(apiClient, 'request').mockImplementation(async (_method, path) => (path.endsWith('/payment-providers')
    ? { schema_version: 'payment-provider-eligibility-v1', providers: [{ provider_code: 'stripe', eligible: true }, { provider_code: 'paypal', eligible: true }] }
    : { schema_version: 'payment-provider-connection-v1', status: 'DISCONNECTED' }) as never);
  vi.spyOn(api, 'get').mockResolvedValue({ googleCloud: 'disconnected', drive: 'disconnected', projectReady: false });
  mount();
  fireEvent.click(await screen.findByRole('button', { name: `Conectar ${name}` }));
  const dialog = screen.getByRole('dialog');
  expect(await within(dialog).findByRole('button', { name: name === 'Stripe' ? 'Continuar con Stripe' : 'Continuar en PayPal' })).toBeDisabled();
  expect(within(dialog).queryByRole('link', { name: /Gestionar .* en NEXUS/ })).not.toBeInTheDocument();
  expect(within(dialog).queryByRole('textbox')).not.toBeInTheDocument();
  expect(within(dialog).queryByRole('button', { name: /Solicitar activación/ })).not.toBeInTheDocument();
  const reads = vi.mocked(apiClient.request).mock.calls.length;
  fireEvent.click(within(dialog).getByRole('button', { name: 'Cerrar' }));
  fireEvent.click(screen.getByRole('button', { name: `Conectar ${name}` }));
  const reopened = screen.getByRole('dialog');
  expect(within(reopened).queryByText('Consultando conexión y disponibilidad…')).not.toBeInTheDocument();
  expect(await within(reopened).findByRole('button', { name: name === 'Stripe' ? 'Continuar con Stripe' : 'Continuar en PayPal' })).toBeDisabled();
  expect(vi.mocked(apiClient.request).mock.calls).toHaveLength(reads);
  await act(async () => { useMastererp.setState({ company: 'another-company', tenant: 'another-tenant' }); });
  expect(await within(screen.getByRole('dialog')).findByRole('button', { name: name === 'Stripe' ? 'Continuar con Stripe' : 'Continuar en PayPal' })).toBeDisabled();
  expect(apiClient.request).toHaveBeenCalledWith('GET', expect.stringContaining('/companies/another-company/nexus/payment-providers'), expect.objectContaining({ headers: expect.objectContaining({ 'x-tenant-id': 'another-tenant' }) }));
});

it('no ofrece administrar PayPal cuando el rol no lo permite', async () => {
  useMastererp.setState(state => ({ ...state, context: { permissions: [] } as never }));
  vi.spyOn(api, 'get').mockResolvedValue({ googleCloud: 'disconnected', drive: 'disconnected', projectReady: false });
  mount();
  fireEvent.click(await screen.findByRole('button', {name: 'Conectar PayPal'}));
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

it('Amazon Vendor Central abre siempre su conexión real, de solo lectura: sin acceso lo explica al pulsar «Conectar» y con acceso deja conectar', async () => {
  window.localStorage.clear();
  let available = false;
  vi.spyOn(api, 'get').mockImplementation(async path => path === '/connections/amazon-vendor'
    ? { connection: { status: 'disconnected' }, available, accessAllowed: true, setup: vendorSetup } as never
    : { googleCloud: 'disconnected', drive: 'disconnected', projectReady: false } as never);
  mount();
  fireEvent.click(await screen.findByRole('button', { name: 'Conectar Amazon Vendor Central' }));
  const closed = screen.getByRole('dialog');
  expect(within(closed).queryByRole('button', { name: /Solicitar activación/ })).not.toBeInTheDocument();
  fireEvent.click(await within(closed).findByRole('button', { name: 'Conectar Amazon Vendor' }));
  expect(within(closed).getByText(UNAVAILABLE)).toHaveTextContent(/^Amazon Vendor Central todavía/);
  expect(window.localStorage.getItem('uonify.nexus.requested')).toBeNull();
  available = true;
  fireEvent.click(within(closed).getByRole('button', { name: 'Cerrar' }));
  fireEvent.click(await screen.findByRole('button', { name: 'Conectar Amazon Vendor Central' }));
  const dialog = screen.getByRole('dialog');
  expect(await within(dialog).findByRole('button', { name: 'Conectar Amazon Vendor' })).toBeEnabled();
  expect(within(dialog).queryByText(UNAVAILABLE)).not.toBeInTheDocument();
  expect(within(dialog).getByText('Conecta tu cuenta de proveedor de Amazon con Uonify y consulta aquí el estado de la conexión.')).toBeInTheDocument();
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

it('mientras Amazon Vendor Central carga o falla, su fila lo dice y deja reintentar: nunca ofrece conectar a ciegas ni una solicitud', async () => {
  window.localStorage.clear();
  let calls = 0;
  let fail = () => {};
  vi.spyOn(api, 'get').mockImplementation(path => (path !== '/connections/amazon-vendor' ? Promise.resolve({ googleCloud: 'disconnected', drive: 'disconnected', projectReady: false })
    : calls++ === 0 ? new Promise((_, reject) => { fail = () => reject(new Error('Sin respuesta')); })
      : Promise.resolve({ connection: { status: 'connected', connectedAt: '2026-12-07T10:30:00+00:00' }, available: true, accessAllowed: true, setup: vendorSetup })) as never);
  mount();
  await screen.findByText('Google Cloud');
  expect(screen.getByRole('button', { name: 'Comprobando Amazon Vendor Central' })).toBeDisabled();
  expect(screen.getByText('Comprobando conexión…')).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: /^(Conectar|Activar) Amazon Vendor Central$/ })).not.toBeInTheDocument();
  await act(async () => fail());
  const retry = await screen.findByRole('button', { name: 'Reintentar Amazon Vendor Central' });
  expect(screen.getByText('No se pudo comprobar')).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: /^(Conectar|Activar) Amazon Vendor Central$/ })).not.toBeInTheDocument();
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  fireEvent.click(retry);
  expect(await screen.findByRole('button', { name: 'Gestionar Amazon Vendor Central' })).toBeInTheDocument();
  expect(screen.queryByText('No se pudo comprobar')).not.toBeInTheDocument();
  expect(window.localStorage.getItem('uonify.nexus.requested')).toBeNull();
});

it('si la comprobación de Amazon Vendor Central falla después de estar conectado, su fila deja de decir «Conectado» y no cuenta entre las conectadas', async () => {
  let down = false;
  vi.spyOn(api, 'get').mockImplementation(async path => {
    if (path !== '/connections/amazon-vendor') return { googleCloud: 'disconnected', drive: 'disconnected', projectReady: false } as never;
    if (down) throw new Error('Sin respuesta');
    return { connection: { status: 'connected', connectedAt: '2026-12-07T10:30:00+00:00' }, available: true, accessAllowed: true, setup: vendorSetup } as never;
  });
  mount();
  expect(await screen.findByRole('button', { name: 'Gestionar Amazon Vendor Central' })).toBeInTheDocument();
  expect(screen.getByText('Conectado')).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Conectadas 1' })).toBeInTheDocument();
  down = true;
  fireEvent.click(screen.getByRole('button', { name: 'Actualizar conexiones' }));
  expect(await screen.findByRole('button', { name: 'Reintentar Amazon Vendor Central' })).toBeInTheDocument();
  expect(screen.getByText('No se pudo comprobar')).toBeInTheDocument();
  expect(screen.queryByText('Conectado')).not.toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Gestionar Amazon Vendor Central' })).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Conectadas 0' }));
  expect(screen.queryByText('Amazon Vendor Central')).not.toBeInTheDocument();
});
