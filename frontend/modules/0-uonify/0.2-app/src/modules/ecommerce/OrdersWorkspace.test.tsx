import { act, cleanup, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { createMemoryRouter, RouterProvider } from 'react-router';
import { api } from '@/shared/api/client';
import { useMastererp } from '../erp/hooks/useMastererp';
import { workspaceRoutes } from './routes';
import './OrdersWorkspace';

const initial = useMastererp.getState();
const list = '/espacio/ecommerce/pedidos';
const at = '2026-12-08T13:00:00Z';

function show(path: string, permissions = ['operations.orders.read'], status: typeof initial.status = 'connected') {
  useMastererp.setState({
    check: async () => {},
    status, tenant: 'tenant', company: 'one',
    context: {
      tenant_id: 'tenant', modules: ['digital_sales.ecommerce'], permissions,
      companies: [{ id: 'one', name: 'Tienda 1' }, { id: 'two', name: 'Tienda 2' }],
    },
  });
  const router = createMemoryRouter([{ path: '/espacio', children: workspaceRoutes }],
    { initialEntries: [path] });
  render(<RouterProvider router={router} />);
}

afterEach(() => {
  cleanup();
  useMastererp.setState(initial, true);
  vi.restoreAllMocks();
});

test('abre la ficha por URL, vuelve al listado y monta solo la empresa elegida', async () => {
  const user = userEvent.setup();
  const get = vi.spyOn(api, 'get').mockImplementation(async path => {
    const company = path.includes('/companies/one/') ? 'one' : 'two';
    const order = { id: 'pedido', number: company === 'one' ? 'ORD-UNO' : 'ORD-DOS',
      status: 'PENDING', items: [], created_at: at, updated_at: at, total: 1, currency: 'EUR',
      payment_snapshot: { currency: 'USD', amounts_by_currency: { USD: '1.18', VES: '440' } } };
    return path.endsWith('/pedido') ? order as never : { items: [order] } as never;
  });
  show(list + '/pedido');
  expect(await screen.findByRole('heading', { name: 'Pedido ORD-UNO' }, { timeout: 5000 })).toBeVisible();
  expect(screen.getByText('Equivalente en bolívares')).toBeVisible();
  expect(screen.queryByText('Marcar como Confirmado')).not.toBeInTheDocument();
  await user.click(screen.getByRole('button', { name: 'Volver a pedidos' }));
  const order = await screen.findByRole('link', { name: 'ORD-UNO' });
  expect(order).toHaveAttribute('href', list + '/pedido');
  expect(screen.getByText('Tiendas').closest('summary')).toBeInTheDocument();
  expect(screen.getByText('Catálogo').closest('summary')).toBeInTheDocument();
  expect(screen.getByText('Entrega por tienda').closest('[aria-disabled="true"]')).not.toBeNull();
  expect(screen.getByRole('link', { name: 'Pedidos', hidden: true })).toHaveAttribute('aria-current', 'page');
  expect(screen.queryByRole('checkbox', { name: 'Seleccionar todos' })).not.toBeInTheDocument();
  expect(screen.queryByRole('combobox', { name: 'Acción agrupada' })).not.toBeInTheDocument();
  act(() => useMastererp.setState({ company: 'two' }));
  expect(screen.queryByRole('link', { name: 'ORD-UNO' })).not.toBeInTheDocument();
  expect(await screen.findByRole('link', { name: 'ORD-DOS' })).toBeVisible();
  expect(get).toHaveBeenCalledWith(expect.stringContaining('/companies/two/orders'), expect.anything());
}, 12000);

test('sin lectura de pedidos no llama a la API', async () => {
  const get = vi.spyOn(api, 'get');
  show(list, []);
  expect(await screen.findByText('Tu cuenta no tiene acceso a Pedidos en este espacio.')).toBeVisible();
  expect(get).not.toHaveBeenCalled();
});


test('una sesión sin vínculo válido no ofrece otro inicio de sesión ni consulta pedidos', async () => {
  const get = vi.spyOn(api, 'get');
  show(list, [], 'error');
  expect(await screen.findByText(/aún no tiene acceso verificado a Pedidos/)).toBeVisible();
  expect(screen.queryByRole('button', { name: 'Conectar MasterERP' })).not.toBeInTheDocument();
  expect(get).not.toHaveBeenCalled();
});


test('un vínculo bloqueado ofrece recuperar la cuenta desde Ecommerce', async () => {
  show(list, [], 'error');
  act(() => useMastererp.setState({ recoveryRequired: true }));
  expect(await screen.findByRole('button', { name: 'Recuperar conexión' })).toBeVisible();
  expect(screen.queryByRole('button', { name: 'Revalidar acceso' })).not.toBeInTheDocument();
});
