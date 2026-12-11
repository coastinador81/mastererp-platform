import { act, cleanup, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { api } from '@/shared/api/client';
import { ErpConnectionCard } from '../components/ErpConnectionCard';
import { useMastererp } from '../hooks/useMastererp';
import { openSignIn } from '@/modules/auth';

vi.mock('@/shared/api/config', async original => ({
  ...(await original<Record<string, unknown>>()), USE_MOCKS: false,
}));
vi.mock('@/modules/auth', async original => ({
  ...(await original<typeof import('@/modules/auth')>()),
  openSignIn: vi.fn(),
}));

const initial = useMastererp.getState();
afterEach(() => {
  cleanup();
  useMastererp.setState(initial, true);
  vi.restoreAllMocks();
  vi.mocked(openSignIn).mockClear();
});

test('reauthorize offers recovery in Ecommerce and preserves its return destination', async () => {
  vi.spyOn(api, 'get').mockResolvedValue({ connection: { status: 'reauthorize' } });
  await act(() => useMastererp.getState().check());
  render(<ErpConnectionCard contextOnly />);
  expect(screen.getByText(/Tu acceso necesita renovarse/)).toBeVisible();
  await userEvent.click(screen.getByRole('button', { name: 'Volver a iniciar sesión' }));
  expect(openSignIn).toHaveBeenCalledWith({ reauthenticate:true, service:'ecommerce' });
  expect(screen.queryByText('Sin conectar')).not.toBeInTheDocument();
  expect(useMastererp.getState().company).toBe('');
});

test('a temporary directory error offers retry rather than claiming missing permissions', async () => {
  vi.spyOn(api, 'get').mockResolvedValue({
    connection: { status: 'connected', spaces: [], companies: [] }, listingError: 'erp_unavailable',
  });
  await act(() => useMastererp.getState().check());
  render(<ErpConnectionCard contextOnly />);
  expect(screen.getByRole('button', { name: 'Revalidar acceso' })).toBeVisible();
  expect(screen.queryByText(/No hay empresas activas/)).not.toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Renovar acceso a MasterERP' })).not.toBeInTheDocument();
});

test('missing membership does not offer a reconnect that grants access', async () => {
  const get = vi.spyOn(api, 'get').mockResolvedValue({ connection: { status: 'not_linked' } });
  await act(() => useMastererp.getState().check());
  render(<ErpConnectionCard contextOnly />);
  expect(screen.getByText(/Tu identidad todavía no tiene acceso asignado/)).toBeVisible();
  expect(screen.queryByRole('button', { name: 'Renovar acceso a MasterERP' })).not.toBeInTheDocument();
  expect(screen.queryByText('Acceso unificado')).not.toBeInTheDocument();
  expect(get).toHaveBeenCalledTimes(1);
});

test('a single unselected space can be selected', async () => {
  vi.spyOn(api, 'get').mockResolvedValue({
    connection: { status: 'connected', spaces: [{ id: 'one', name: 'Espacio' }], tenantId: null },
  });
  await act(() => useMastererp.getState().check());
  render(<ErpConnectionCard contextOnly />);
  expect(screen.getByRole('combobox', { name: 'Espacio' })).toBeVisible();
});
