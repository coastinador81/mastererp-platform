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

beforeAll(async () => {
  // Exclude cold module transforms from the category interaction timeout.
  await import('./CatalogWorkspace');
});

function show(path: string, permissions = ['operations.orders.read'], status: typeof initial.status = 'connected', modules = ['digital_sales.ecommerce', 'erp.operations']) {
  useMastererp.setState({
    check: async () => {},
    status, tenant: 'tenant', company: 'one',
    context: {
      tenant_id: 'tenant', modules, permissions,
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
  expect(screen.queryByText('Entrega por tienda')).not.toBeInTheDocument();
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
  expect(await screen.findByText('Tu cuenta no tiene acceso a esta sección en este espacio.')).toBeVisible();
  expect(get).not.toHaveBeenCalled();
});

test('un enlace directo a un nodo selecciona la ficha solicitada', async () => {
  vi.spyOn(api,'get').mockResolvedValue({items:[
    {id:'first',name:'Nodo primero',status:'ACTIVE',configuration:{},location:{}},
    {id:'second',name:'Nodo solicitado',status:'ACTIVE',configuration:{},location:{}},
  ]} as never);
  show('/espacio/ecommerce/nodos/second',['operations.nodes.read']);
  expect(await screen.findByRole('heading',{name:'Nodo solicitado'})).toBeVisible();
});


test('una sesión sin vínculo válido no ofrece otro inicio de sesión ni consulta pedidos', async () => {
  const get = vi.spyOn(api, 'get');
  show(list, [], 'error');
  expect(await screen.findByText('No se ha podido verificar el acceso. Vuelve a intentarlo.')).toBeVisible();
  expect(screen.queryByRole('button', { name: 'Conectar MasterERP' })).not.toBeInTheDocument();
  expect(get).not.toHaveBeenCalled();
});


test('consulta configuración de tienda con lectura Ecommerce y sin acceso a nodos', async () => {
  const get = vi.spyOn(api, 'get').mockImplementation(async path =>
    (path.endsWith('/selection') ? { store_id: null } : { items: [] }) as never,
  );
  show('/espacio/ecommerce/configuracion-tienda', ['digital_sales.ecommerce.read']);
  expect(await screen.findByText('Aún no hay tiendas en esta empresa')).toBeVisible();
  expect(screen.getByRole('button', { name: /Nueva tienda/ })).toBeDisabled();
  expect(get).toHaveBeenCalledWith(expect.stringContaining('/stores/payment-providers'), expect.anything());
  expect(get.mock.calls.some(([path]) => path.endsWith('/nodes'))).toBe(false);
});

test('consulta entrega de otra tienda como lector sin persistir la selección', async () => {
  const user = userEvent.setup();
  const get = vi.spyOn(api, 'get').mockImplementation(async path => {
    if (path.endsWith('/stores')) return { items: [{ id: 'one', name: 'Tienda Norte' }, { id: 'two', name: 'Tienda Sur' }] } as never;
    if (path.endsWith('/selection')) return { store_id: 'one' } as never;
    return { items: [] } as never;
  });
  const fetchSpy = vi.spyOn(globalThis, 'fetch');
  show('/espacio/ecommerce/entrega-por-tienda', ['digital_sales.ecommerce.read', 'transport.delivery_methods.read']);
  expect(await screen.findByText('No hay métodos activos')).toBeVisible();
  await user.selectOptions(screen.getByLabelText('Tienda que estás configurando'), 'two');
  expect(get).toHaveBeenCalledWith(expect.stringContaining('/stores/two/delivery-methods'), expect.anything());
  expect(screen.queryByRole('button', { name: 'Guardar configuración' })).not.toBeInTheDocument();
  expect(fetchSpy.mock.calls.some(([url, options]) => String(url).endsWith('/selection') && options?.method === 'PUT')).toBe(false);
});

test('Rutas carga los datos de planificación al pulsar Nueva ruta', async () => {
  const user = userEvent.setup();
  const get = vi.spyOn(api, 'get').mockResolvedValue({ items: [] } as never);
  show('/espacio/ecommerce/rutas', [
    'operations.routes.read', 'operations.routes.write', 'operations.orders.read', 'operations.nodes.read',
  ]);
  expect(await screen.findByText('No hay rutas planificadas.')).toBeVisible();
  expect(get.mock.calls.some(([path]) => path.includes('/orders?status=READY') || path.endsWith('/nodes'))).toBe(false);
  await user.click(screen.getByRole('button', { name: /Nueva ruta/ }));
  expect(get).toHaveBeenCalledWith(expect.stringContaining('/orders?status=READY'), expect.anything());
  expect(get).toHaveBeenCalledWith(expect.stringContaining('/nodes'), expect.anything());
});

test('Entrega conserva la predeterminada al reordenar las opciones', async () => {
  const user = userEvent.setup();
  const methods = [
    { id: 'pickup', name: 'Retiro en tienda', type: 'PICKUP', configuration: { node_ids: ['north'] } },
    { id: 'delivery', name: 'Reparto propio', type: 'OWN_DELIVERY', configuration: { node_ids: ['north'] } },
  ];
  vi.spyOn(api, 'get').mockImplementation(async path => {
    if (path.endsWith('/stores')) return { items: [{ id: 'one', name: 'Tienda Norte' }] } as never;
    if (path.endsWith('/selection')) return { store_id: 'one' } as never;
    if (path.includes('/delivery-methods?')) return { items: methods } as never;
    return { items: [
      { method_id: 'pickup', node_id: 'north', default: true, position: 10 },
      { method_id: 'delivery', node_id: 'north', default: false, position: 20 },
    ] } as never;
  });
  show('/espacio/ecommerce/entrega-por-tienda', ['digital_sales.ecommerce.read', 'digital_sales.ecommerce.write']);
  const region = await screen.findByRole('list', { name: 'Opciones publicadas' });
  screen.getByRole('button', { name: /Reordenar Reparto propio/ }).focus();
  await user.keyboard('{ArrowUp}');
  const rows = region.querySelectorAll('li');
  expect(rows[0]).toHaveTextContent('Reparto propio');
  expect(rows[1]).toHaveTextContent('Predeterminada');
});

test('abre una categoría del catálogo y vuelve a su directorio dentro del espacio', async () => {
  const user = userEvent.setup();
  const category = { slug: 'bebidas', name: 'Bebidas', status: 'ACTIVE', version: 1 };
  const get = vi.spyOn(api, 'get').mockImplementation(async path =>
    (path.endsWith('/categories/bebidas') ? category : { items: [category], total: 1 }) as never,
  );
  show('/espacio/ecommerce/catalogo/categorias/bebidas', ['catalog.categories.read'], 'connected',
    ['digital_sales.ecommerce', 'erp.catalog']);
  expect(await screen.findByRole('heading', { name: 'Bebidas' })).toBeVisible();
  expect(screen.queryByRole('button', { name: /^Guardar/ })).not.toBeInTheDocument();
  await user.click(screen.getByRole('link', { name: /Volver a categorías/i }));
  expect(await screen.findByRole('link', { name: 'Bebidas' })).toHaveAttribute('href', '/espacio/ecommerce/catalogo/categorias/bebidas');
  expect(get).toHaveBeenCalledWith(expect.stringContaining('/v1/catalog/categories/bebidas'), expect.anything());
});

test('los enlaces del pedido a Rutas sirven también al abrir otra pestaña', async () => {
  const user = userEvent.setup();
  const route = 'ruta-operativa';
  vi.spyOn(api, 'get').mockImplementation(async path => (path.endsWith('/pedido') ? {
    id: 'pedido', number: 'ORD-RUTA', status: 'OUT_FOR_DELIVERY', route_ref: route,
    items: [], created_at: at, updated_at: at, total: 1, currency: 'EUR',
    delivery_attempts: [{route_id: route, status: 'FAILED', updated_at: at}],
  } : {items: []}) as never);
  show(list + '/pedido');
  expect(await screen.findByRole('heading', {name: 'Pedido ORD-RUTA'})).toBeVisible();
  expect(screen.getByRole('link', {name: 'Ver rutas'})).toHaveAttribute('href', '/espacio/ecommerce/rutas/' + route);
  await user.click(screen.getByText('Historial del pedido'));
  await user.click(screen.getByText('Intentos de entrega'));
  const routes = screen.getAllByRole('link', {name: /Ruta #/});
  expect(routes).toHaveLength(2);
  routes.forEach(link => expect(link).toHaveAttribute('href', '/espacio/ecommerce/rutas/' + route));
});

test('Traducciones abre como página independiente y un lector no puede guardar', async () => {
  vi.spyOn(api, 'get').mockImplementation(async path => (path.endsWith('/selection')
    ? {store_id: 'salas'} : {items: [{id: 'salas', name: 'Salas Correia', version: 12, domain: 'salascorreia.pt', configuration: {currency: 'EUR'}}]}) as never);
  show('/espacio/ecommerce/traducciones', ['digital_sales.ecommerce.read']);
  expect(await screen.findByRole('heading', {name: 'Traducciones'})).toBeVisible();
  expect(await screen.findByRole('button', {name: 'Guardar traducciones'})).toBeDisabled();
  expect(screen.getByRole('combobox', {name: /Idioma base/})).toBeDisabled();
});
