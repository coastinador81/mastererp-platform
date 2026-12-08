import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { api } from '@/shared/api/client';
import { ConversationConnectionRequest } from '../components/ConversationConnectionRequest';
import { useComposerStore } from '../hooks/composerStore';
import { closeGoogleConnection, openGoogleConnection, useConnectionRequest } from '../hooks/connectionRequest';
import { ConversationShown } from '../hooks/conversationShown';

const READY_TEXT = 'Listo: conexión con Google actualizada. Ya puedes seguir.';
const identity = vi.hoisted(() => ({ account: 'owner@example.test', status: 'ready' }));
vi.mock('@/modules/auth', () => ({ currentAccountEmail: () => identity.account,
  useSession: () => ({ status: identity.status, user: { email: identity.account } }), AccountDeletionControl: () => null }));
vi.mock('@/modules/amazon', () => ({ AmazonConversationConnection: () => null }));
vi.mock('@/modules/drive', () => ({ DriveConnectionSettings: () => null }));
vi.mock('@/modules/blender', () => ({ BlenderConnectionSettings: () => null }));
vi.mock('@/modules/cloud', () => ({ CONNECTION_READY: 'Listo: conexión con Google actualizada. Ya puedes seguir.',
  GoogleCloudConnection: ({ onReady, onPreparing, short, checkPermission, onUnconfirmed, onHeld, onBusyChange, visible }: { onReady?: (message: string) => void; onPreparing?: (stage: 'pending' | 'running' | null) => void; short?: boolean; checkPermission?: boolean; onUnconfirmed?: (reason: 'checking' | 'failed' | null) => void; onHeld?: (title: string | null) => void; onBusyChange?: (busy: boolean) => void; visible?: boolean }) =>
    <section aria-label="Permisos Cloud" data-confirma-permiso={String(!!checkPermission)} data-a-la-vista={String(visible)} data-corta={String(!!short)}><button type="button" onClick={() => onReady?.('Listo: conexión con Google actualizada. Ya puedes seguir.')}>Reautorizar y comprobar</button>
      <div className="cld-preparation"><header>Preparar este proyecto</header></div><button type="button" onClick={() => onPreparing?.('pending')}>Proyecto sin preparar</button><button type="button" onClick={() => onPreparing?.('running')}>Preparación en marcha</button><button type="button" onClick={() => onPreparing?.(null)}>Sin preparación</button>
      <button type="button" onClick={() => onReady?.('Listo: tu proyecto está preparado para Uony. Ya puedes seguir.')}>Preparación terminada</button>
      <button type="button" onClick={() => onBusyChange?.(true)}>Comprobando el proyecto</button><button type="button" onClick={() => onBusyChange?.(false)}>Proyecto comprobado</button>
      <button type="button" onClick={() => onUnconfirmed?.('checking')}>Confirmando</button><button type="button" onClick={() => onUnconfirmed?.('failed')}>Google no responde</button><button type="button" onClick={() => onUnconfirmed?.(null)}>Confirmado</button>
      <button type="button" onClick={() => onHeld?.('Condiciones actualizadas')}>Condiciones pendientes</button><button type="button" onClick={() => onHeld?.('Completa los datos de tu cuenta')}>Datos pendientes</button><button type="button" onClick={() => onHeld?.('')}>Pendiente sin título</button><button type="button" onClick={() => onHeld?.(null)}>Nada pendiente</button></section> }));

beforeEach(() => { identity.account = 'owner@example.test'; identity.status = 'ready'; closeGoogleConnection(); });
afterEach(() => vi.restoreAllMocks());
function mount() {
  const cache = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const view = render(<QueryClientProvider client={cache}><ConversationConnectionRequest /></QueryClientProvider>);
  return { ...view, cache };
}

it('«Configurar IA» abre la tarjeta de Google ya desplegada sobre la caja, nunca el alta', async () => {
  vi.spyOn(api, 'get').mockResolvedValue({ connection: { status: 'reauthorize', projectId: 'customer-project', checks: { ready: true } } });
  mount();
  expect(screen.queryByRole('region', { name: 'Permisos Cloud' })).not.toBeInTheDocument();
  act(openGoogleConnection);
  const panel = await screen.findByRole('region', { name: 'Permisos Cloud' });
  expect(panel).toBeVisible();
  expect(panel).toHaveAttribute('data-confirma-permiso', 'true');
  expect(await screen.findByText('Requiere autorización')).toBeVisible();
  expect(screen.queryByLabelText('Preparar tu cuenta con Uony')).not.toBeInTheDocument();
  expect(screen.queryByRole('heading', { name: 'Condiciones de Uonify' })).not.toBeInTheDocument();
  expect(useConnectionRequest.getState()).toMatchObject({ account: 'owner@example.test', settled: false });
});

it('cuando la conexión queda lista lo dice, se recoge, refresca la IA y se puede retirar', async () => {
  vi.spyOn(api, 'get').mockResolvedValue({ connection: { status: 'connected', projectId: 'customer-project', checks: { ready: true } } });
  const { cache } = mount();
  act(openGoogleConnection);
  await screen.findByText('Conectado');
  const invalidate = vi.spyOn(cache, 'invalidateQueries');
  fireEvent.click(screen.getByRole('button', { name: 'Reautorizar y comprobar' }));
  expect(await screen.findByText(READY_TEXT)).toBeVisible();
  expect(screen.queryByRole('region', { name: 'Permisos Cloud' })).not.toBeInTheDocument();
  expect(invalidate).toHaveBeenCalledWith({ queryKey: ['uony-options', 'owner@example.test'] });
  expect(useConnectionRequest.getState().settled).toBe(true);
  await waitFor(() => expect(screen.getByRole('button', { name: 'Gestionar Google Cloud' })).toHaveFocus());
  fireEvent.click(screen.getByRole('button', { name: 'Cerrar conexión con Google Cloud' }));
  expect(screen.queryByText(READY_TEXT)).not.toBeInTheDocument();
  expect(useConnectionRequest.getState().account).toBeNull();
});

it('volver a abrirla no arrastra el «Listo» anterior y un cambio de sesión la retira', async () => {
  vi.spyOn(api, 'get').mockResolvedValue({ connection: { status: 'connected', projectId: 'customer-project', checks: { ready: true } } });
  mount();
  act(openGoogleConnection);
  fireEvent.click(await screen.findByRole('button', { name: 'Reautorizar y comprobar' }));
  await screen.findByText(READY_TEXT);
  fireEvent.click(screen.getByRole('button', { name: 'Gestionar Google Cloud' }));
  expect(screen.queryByText(READY_TEXT)).not.toBeInTheDocument();
  expect(screen.getByRole('region', { name: 'Permisos Cloud' })).toBeVisible();
  act(() => { window.dispatchEvent(new Event('uonify:identity-changed')); });
  expect(screen.queryByRole('region', { name: 'Permisos Cloud' })).not.toBeInTheDocument();
});

it('no se abre mientras la cuenta no ha terminado su alta ni para otra sesión', () => {
  identity.status = 'onboarding';
  const view = mount();
  act(openGoogleConnection);
  expect(view.container).toBeEmptyDOMElement();
  identity.status = 'ready'; identity.account = 'other@example.test';
  view.rerender(<QueryClientProvider client={new QueryClient()}><ConversationConnectionRequest /></QueryClientProvider>);
  expect(view.container).toBeEmptyDOMElement();
});

it('cada clic en «Configurar IA» la despliega, también si ya estaba lista y recogida', async () => {
  vi.spyOn(api, 'get').mockResolvedValue({ connection: { status: 'connected', projectId: 'customer-project', checks: { ready: true } } });
  mount();
  act(openGoogleConnection);
  fireEvent.click(await screen.findByRole('button', { name: 'Reautorizar y comprobar' }));
  expect(await screen.findByText(READY_TEXT)).toBeVisible();
  expect(screen.queryByRole('region', { name: 'Permisos Cloud' })).not.toBeInTheDocument();
  act(openGoogleConnection);
  expect(screen.getByRole('region', { name: 'Permisos Cloud' })).toBeVisible();
  expect(screen.queryByText(READY_TEXT)).not.toBeInTheDocument();
  expect(useConnectionRequest.getState().settled).toBe(false);
  // Con la tarjeta ya desplegada, otro clic la deja desplegada.
  act(openGoogleConnection);
  expect(screen.getByRole('region', { name: 'Permisos Cloud' })).toBeVisible();
});

it('Escape la retira entera, como su aspa, y devuelve el foco a la caja de escribir', async () => {
  vi.spyOn(api, 'get').mockResolvedValue({ connection: { status: 'connected', projectId: 'customer-project', checks: { ready: true } } });
  mount();
  act(openGoogleConnection);
  const focus = useComposerStore.getState().focusTick;
  fireEvent.keyDown(await screen.findByRole('region', { name: 'Permisos Cloud' }), { key: 'Escape' });
  expect(screen.queryByRole('region', { name: 'Conexión con Google Cloud en esta conversación' })).not.toBeInTheDocument();
  expect(useConnectionRequest.getState().account).toBeNull();
  expect(useComposerStore.getState().focusTick).toBe(focus + 1);
  // Al no quedar recogida a medias, el siguiente clic la abre de nuevo desplegada.
  act(openGoogleConnection);
  expect(await screen.findByRole('region', { name: 'Permisos Cloud' })).toBeVisible();
});

it('la cabecera no dice «Conectado» mientras Google no ha confirmado el permiso', async () => {
  vi.spyOn(api, 'get').mockResolvedValue({ connection: { status: 'connected', projectId: 'customer-project', checks: { ready: true } } });
  mount();
  act(openGoogleConnection);
  expect(await screen.findByText('Conectado')).toBeVisible();
  fireEvent.click(screen.getByRole('button', { name: 'Confirmando' }));
  expect(screen.getByText('Comprobando conexión')).toBeVisible();
  fireEvent.click(screen.getByRole('button', { name: 'Google no responde' }));
  expect(screen.getByText('No se pudo comprobar')).toBeVisible();
  expect(screen.queryByText('Conectado')).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Confirmado' }));
  expect(screen.getByText('Conectado')).toBeVisible();
});

it('con algo pendiente en Uonify la cabecera dice qué se pide: ni «Conectado» ni que Google no se pudo comprobar', async () => {
  vi.spyOn(api, 'get').mockResolvedValue({ connection: { status: 'connected', projectId: 'customer-project', checks: { ready: true } } });
  mount();
  act(openGoogleConnection);
  expect(await screen.findByText('Conectado')).toBeVisible();
  fireEvent.click(screen.getByRole('button', { name: 'Condiciones pendientes' }));
  expect(screen.getByText('Condiciones actualizadas')).toHaveClass('conversation-connection-state');
  expect(screen.queryByText('Conectado')).not.toBeInTheDocument();
  // Manda lo que Uonify pide, diga lo que diga a la vez la tarjeta sobre Google.
  for (const name of ['Google no responde', 'Confirmando']) {
    fireEvent.click(screen.getByRole('button', { name }));
    expect(screen.getByText('Condiciones actualizadas')).toBeVisible();
    expect(screen.queryByText('No se pudo comprobar')).not.toBeInTheDocument();
    expect(screen.queryByText('Comprobando conexión')).not.toBeInTheDocument();
  }
  fireEvent.click(screen.getByRole('button', { name: 'Confirmado' }));
  fireEvent.click(screen.getByRole('button', { name: 'Datos pendientes' }));
  expect(screen.getByText('Completa los datos de tu cuenta')).toHaveClass('conversation-connection-state');
  fireEvent.click(screen.getByRole('button', { name: 'Nada pendiente' }));
  expect(screen.getByText('Conectado')).toBeVisible();
});

it.each([[true, 'Conectado'], [false, 'Proyecto por configurar']])('mientras Uonify espera algo y aún no hay título de lo que pide, la cabecera no da la conexión por buena (proyecto listo: %s)', async (ready, before) => {
  vi.spyOn(api, 'get').mockResolvedValue({ connection: { status: 'connected', projectId: 'customer-project', checks: { ready } } });
  mount();
  act(openGoogleConnection);
  expect(await screen.findByText(before)).toBeVisible();
  // P. ej., tras volver a autorizar Google con condiciones pendientes, mientras se comprueba el proyecto.
  fireEvent.click(screen.getByRole('button', { name: 'Pendiente sin título' }));
  expect(screen.getByText('Comprobando conexión')).toHaveClass('conversation-connection-state');
  expect(screen.queryByText(before)).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Datos pendientes' }));
  expect(screen.getByText('Completa los datos de tu cuenta')).toHaveClass('conversation-connection-state');
  expect(screen.queryByText('Comprobando conexión')).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Nada pendiente' }));
  expect(screen.getByText(before)).toBeVisible();
});

it('mientras comprueba el proyecto no se puede retirar, ni con Escape ni con el aspa', async () => {
  vi.spyOn(api, 'get').mockResolvedValue({ connection: { status: 'connected', projectId: 'customer-project', checks: { ready: true } } });
  mount();
  act(openGoogleConnection);
  const panel = await screen.findByRole('region', { name: 'Permisos Cloud' });
  fireEvent.click(screen.getByRole('button', { name: 'Comprobando el proyecto' }));
  expect(screen.getByRole('button', { name: 'Cerrar conexión con Google Cloud' })).toBeDisabled();
  fireEvent.keyDown(panel, { key: 'Escape' });
  expect(screen.getByRole('region', { name: 'Permisos Cloud' })).toBeVisible();
  expect(useConnectionRequest.getState().account).toBe('owner@example.test');
  fireEvent.click(screen.getByRole('button', { name: 'Proyecto comprobado' }));
  fireEvent.keyDown(panel, { key: 'Escape' });
  expect(screen.queryByRole('region', { name: 'Permisos Cloud' })).not.toBeInTheDocument();
});

it('solo la tarjeta desplegada pregunta a Google: recogida, deja de estar a la vista', async () => {
  vi.spyOn(api, 'get').mockResolvedValue({ connection: { status: 'connected', projectId: 'customer-project', checks: { ready: true } } });
  mount();
  act(openGoogleConnection);
  expect(await screen.findByRole('region', { name: 'Permisos Cloud' })).toHaveAttribute('data-a-la-vista', 'true');
  fireEvent.click(screen.getByRole('button', { name: 'Reautorizar y comprobar' }));
  expect(await screen.findByText(READY_TEXT)).toBeVisible();
  expect(screen.getByRole('region', { name: 'Permisos Cloud', hidden: true })).toHaveAttribute('data-a-la-vista', 'false');
});

it('desplegada dentro de una conversación oculta no está a la vista hasta que la conversación se ve', async () => {
  vi.spyOn(api, 'get').mockResolvedValue({ connection: { status: 'connected', projectId: 'customer-project', checks: { ready: true } } });
  const cache = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const card = (shown: boolean) => <QueryClientProvider client={cache}><ConversationShown value={shown}><ConversationConnectionRequest /></ConversationShown></QueryClientProvider>;
  const view = render(card(false));
  act(openGoogleConnection);
  expect(await screen.findByRole('region', { name: 'Permisos Cloud' })).toHaveAttribute('data-a-la-vista', 'false');
  view.rerender(card(true));
  expect(screen.getByRole('region', { name: 'Permisos Cloud' })).toHaveAttribute('data-a-la-vista', 'true');
});

it('con un proyecto por preparar o preparándose la cabecera lo dice, y al terminar da el «Listo» del proyecto', async () => {
  vi.spyOn(api, 'get').mockResolvedValue({ connection: { status: 'connected', projectId: 'customer-project', checks: { ready: true } } });
  mount();
  act(openGoogleConnection);
  await screen.findByText('Conectado');
  // En la conversación la tarjeta va corta mientras prepara.
  expect(screen.getByRole('region', { name: 'Permisos Cloud' })).toHaveAttribute('data-corta', 'true');
  fireEvent.click(screen.getByRole('button', { name: 'Proyecto sin preparar' }));
  expect(await screen.findByText('Proyecto por preparar')).toBeVisible();
  fireEvent.click(screen.getByRole('button', { name: 'Preparación en marcha' }));
  expect(await screen.findByText('Preparando el proyecto')).toBeVisible();
  fireEvent.click(screen.getByRole('button', { name: 'Sin preparación' }));
  expect(await screen.findByText('Conectado')).toBeVisible();
  fireEvent.click(screen.getByRole('button', { name: 'Preparación terminada' }));
  expect(await screen.findByText('Listo: tu proyecto está preparado para Uony. Ya puedes seguir.')).toBeVisible();
  expect(screen.queryByText(READY_TEXT)).not.toBeInTheDocument();
  expect(screen.queryByRole('region', { name: 'Permisos Cloud' })).not.toBeInTheDocument();
  expect(useConnectionRequest.getState().settled).toBe(true);
});

it('si la preparación termina mientras el cliente escribe en otro sitio, no le quita el foco', async () => {
  vi.spyOn(api, 'get').mockResolvedValue({ connection: { status: 'connected', projectId: 'customer-project', checks: { ready: true } } });
  mount();
  act(openGoogleConnection);
  await screen.findByText('Conectado');
  const box = document.body.appendChild(document.createElement('textarea'));
  try {
    box.focus();
    fireEvent.click(screen.getByRole('button', { name: 'Preparación terminada' }));
    await screen.findByText('Listo: tu proyecto está preparado para Uony. Ya puedes seguir.');
    await new Promise(resolve => requestAnimationFrame(resolve));
    expect(box).toHaveFocus();
  } finally { box.remove(); }
});

it('en cada fase de la preparación deja su título a la vista dentro de la tarjeta, que tiene desplazamiento propio', async () => {
  vi.spyOn(api, 'get').mockResolvedValue({ connection: { status: 'connected', projectId: 'customer-project', checks: { ready: true } } });
  const scroll = vi.fn();
  const original = Object.getOwnPropertyDescriptor(Element.prototype, 'scrollIntoView');
  Object.defineProperty(Element.prototype, 'scrollIntoView', { configurable: true, writable: true, value: scroll });
  try {
    mount();
    act(openGoogleConnection);
    await screen.findByText('Conectado');
    expect(scroll).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: 'Proyecto sin preparar' }));
    await screen.findByText('Proyecto por preparar');
    expect(scroll).toHaveBeenCalledTimes(1);
    expect(scroll).toHaveBeenLastCalledWith({ block: 'nearest' });
    expect(scroll.mock.contexts[0]).toBe(document.querySelector('.cld-preparation > header'));
    fireEvent.click(screen.getByRole('button', { name: 'Preparación en marcha' }));
    await screen.findByText('Preparando el proyecto');
    expect(scroll).toHaveBeenCalledTimes(2);
    fireEvent.click(screen.getByRole('button', { name: 'Sin preparación' }));
    await screen.findByText('Conectado');
    expect(scroll).toHaveBeenCalledTimes(2);
  } finally {
    if (original) Object.defineProperty(Element.prototype, 'scrollIntoView', original); else delete (Element.prototype as { scrollIntoView?: unknown }).scrollIntoView;
  }
});
