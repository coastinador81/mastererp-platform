import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClientProvider } from '@tanstack/react-query';
import { api } from '@/shared/api/client';
import { queryClient } from '@/shared/api/queryClient';
import { ActivationCloud } from '../components/ActivationCloud';
import { ActivationComplete } from '../components/ActivationComplete';
import { setSession } from '../state/session';
import { parseSession } from '../model/session';
import type { ActivationState } from '../model/activation';

// En el alta, el identificador técnico del proyecto de Google no se enseña al cliente: solo cuando hace falta para
// elegir (dos proyectos con el mismo nombre, o uno sin nombre). Es la misma regla de la tarjeta de Google Cloud.
vi.mock('@/shared/api/config', () => ({ USE_MOCKS: false, API_BASE: '/api' }));
vi.mock('@/modules/cloud', () => ({ GoogleAccountRule: () => null,
  useCloudWindow: () => ({ pending: null, message: '', open: vi.fn(), focus: vi.fn(), resume: vi.fn() }) }));

const account = 'alta-proyecto@example.test';
const PROJECTS = [
  { id: 'tienda-eu-481516', name: 'Mi tienda' },
  { id: 'pruebas-a-2342', name: 'Pruebas' },
  { id: 'pruebas-b-9001', name: 'Pruebas' },
  { id: 'sin-nombre-77', name: '' },
];
const IDS = /tienda-eu-481516|pruebas-a-2342|pruebas-b-9001|sin-nombre-77|uonify-alta-123/;
const setup = (cloud: Partial<ActivationState['cloud']> = {}): ActivationState => ({ step: 'cloud', drive: { connected: false, deferred: true },
  cloud: { connected: true, ready: false, projectId: null, projectName: null, operation: null, ...cloud }, setupReady: false, aiReady: false, firstIntent: '' });
const compact = () => vi.stubGlobal('matchMedia', vi.fn(() => ({ matches: true, addEventListener: vi.fn(), removeEventListener: vi.fn() })));

beforeEach(() => {
  queryClient.clear();
  setSession(parseSession({ authenticated: true, email: account, account: { provider: 'google' } }));
  vi.spyOn(api, 'get').mockImplementation(async path => {
    if (path === '/connections/google-cloud') return { connection: { status: 'connected' }, available: true, accessAllowed: false, preparationAllowed: true } as never;
    if (path === '/connections/google-cloud/projects') return { projects: PROJECTS } as never;
    if (path === '/connections/google-cloud/billing-accounts') return { accounts: [{ name: 'billingAccounts/own', displayName: 'Mi cuenta', open: true }] } as never;
    throw new Error(`Consulta inesperada: ${path}`);
  });
});
afterEach(() => { queryClient.clear(); vi.restoreAllMocks(); vi.unstubAllGlobals(); });

async function chooseExisting() {
  render(<QueryClientProvider client={queryClient}><ActivationCloud account={account} setup={setup()} onReady={vi.fn(async () => {})} /></QueryClientProvider>);
  await userEvent.click(await screen.findByRole('button', { name: 'No, elegir uno que ya tengo' }));
  const select = screen.getByRole('combobox', { name: 'Tu proyecto de Google' });
  await screen.findByRole('option', { name: 'Mi tienda' });
  return select;
}

it('al elegir proyecto se ve su nombre; el identificador solo si dos se llaman igual o no tiene nombre', async () => {
  const select = await chooseExisting();
  expect(within(select).getAllByRole('option').map(option => option.textContent)).toEqual([
    'Elige tu proyecto', 'Mi tienda', 'Pruebas · pruebas-a-2342', 'Pruebas · pruebas-b-9001', 'sin-nombre-77',
  ]);
  // El valor que se envía sigue siendo el identificador: solo cambia lo que se lee.
  await userEvent.selectOptions(select, 'Mi tienda');
  expect(select).toHaveValue('tienda-eu-481516');
});

it.each([
  { caso: 'un nombre único va sin identificador', value: 'tienda-eu-481516', summary: 'Proyecto: Mi tienda. Conservaremos la facturación del proyecto.', id: false },
  { caso: 'un nombre repetido lleva el identificador, como en el desplegable', value: 'pruebas-b-9001', summary: 'Proyecto: Pruebas · pruebas-b-9001. Conservaremos la facturación del proyecto.', id: true },
])('el resumen antes de autorizar nombra el proyecto elegido: $caso', async ({ value, summary, id }) => {
  compact();
  const select = await chooseExisting();
  await userEvent.selectOptions(select, value);
  await userEvent.click(screen.getByRole('button', { name: 'Continuar a la facturación' }));
  await userEvent.click(screen.getByRole('button', { name: 'Continuar a la autorización' }));
  await userEvent.click(screen.getByRole('button', { name: 'Proyecto y condiciones' }));
  const text = screen.getByText(summary);
  expect(IDS.test(text.textContent ?? '')).toBe(id);
});

it.each([
  { caso: 'en pantalla pequeña', small: true, named: 'Proyecto Uonify comprobado para trabajar con Uony.', unnamed: 'Proyecto de tu cuenta comprobado para trabajar con Uony.' },
  { caso: 'en pantalla grande', small: false, named: 'El proyecto Uonify está comprobado para que Uony pueda utilizar la IA de Google.',
    unnamed: 'El proyecto de tu cuenta está comprobado para que Uony pueda utilizar la IA de Google.' },
])('el cierre del alta nombra el proyecto y, sin nombre, no recurre al identificador: $caso', ({ small, named, unnamed }) => {
  if (small) compact();
  const done = (cloud: Partial<ActivationState['cloud']>) => <ActivationComplete intent="" busy={false} onContinue={vi.fn()}
    state={{ ...setup({ ready: true, projectId: 'uonify-alta-123', ...cloud }), step: 'complete', setupReady: true, aiReady: true }} />;
  const view = render(done({ projectName: 'Uonify' }));
  expect(screen.getByText(named)).toBeInTheDocument();
  view.rerender(done({ projectName: null }));
  expect(screen.getByText(unnamed)).toBeInTheDocument();
  expect(screen.queryByText(IDS)).not.toBeInTheDocument();
});
