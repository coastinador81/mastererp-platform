import { fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { api } from '@/shared/api/client';
import { ServicesMenu } from '../components/ServicesMenu';
import { LiveNexus } from '../components/LiveNexus';
import { LiveServiceView } from '../components/LiveServiceView';
import { LiveServices } from '../components/LiveServices';
import { setUi, workspaceRefs } from '../hooks/uiStore';
import { serviceCatalogForModules } from '../model/services';
vi.mock('@/shared/api/config', () => ({ USE_MOCKS: false, API_BASE: '/api' }));
vi.mock('@/modules/auth', async original => ({ ...await original<typeof import('@/modules/auth')>(),
  currentAccountEmail: () => 'owner@example.test',
  useAccountSummary: () => ({ initial: 'O', name: 'Owner', email: 'owner@example.test', planLabel: 'Prueba' }),
}));
afterEach(() => vi.restoreAllMocks());
it('adapta servicios al catálogo efectivo sin ocultar capacidades nativas de Uonify', () => {
  const catalog = serviceCatalogForModules([
    { code: 'erp.finance', status: 'available' },
    { code: 'erp.transport', status: 'provisioning' },
    { code: 'video.creation', status: 'suspended' },
  ]);
  const status = (id: string) => catalog.find(entry => entry.id === id)?.status;
  expect(status('erp')).toBe('active');
  expect(status('ecommerce')).toBe('unavailable');
  expect(status('logistica')).toBe('soon');
  // Estudio es propio de Uonify: no lo apaga el módulo de MasterERP (dueño, 11-12-2026).
  expect(status('estudio')).toBe('active');
  expect(status('producto')).toBe('unavailable');
  expect(status('nexus')).toBe('active');
});
it('Estudio sigue activo aunque la empresa de MasterERP no tenga contratado video.creation', () => {
  const catalog = serviceCatalogForModules([{ code: 'video.creation', status: 'not_acquired' }, { code: 'uonify.core', status: 'available' }]);
  expect(catalog.find(entry => entry.id === 'estudio')?.status).toBe('active');
});
it('un servicio en «Próximamente» no se activa por tener contratado su módulo', () => {
  const catalog = serviceCatalogForModules([{ code: 'erp.transport', status: 'available' }]);
  expect(catalog.find(entry => entry.id === 'logistica')?.status).toBe('soon');
});
it('el menú deja a la vista los servicios que funcionan y los «Próximamente» bajo su desplegable, deshabilitados', () => {
  const navigate = vi.fn(); workspaceRefs.navigate = navigate;
  setUi({ servicesOpen: true });
  render(<MemoryRouter><ServicesMenu trigger={{ current: null }} /></MemoryRouter>);
  // Orden del dueño (04-12-2026): los «Próximamente» van bajo el desplegable, como antes del 10-11.
  for (const name of ['Producto', 'Estudio', 'ERP', 'Nexus', 'Agentes']) {
    expect(screen.getByRole('button', { name })).toBeEnabled();
  }
  expect(screen.queryByText('Próximamente')).not.toBeInTheDocument();
  const desplegable = screen.getByRole('button', { name: 'Más servicios próximamente' });
  expect(desplegable).toHaveAttribute('aria-expanded', 'false');
  fireEvent.click(desplegable);
  expect(screen.getByRole('button', { name: 'Ocultar próximos' })).toHaveAttribute('aria-expanded', 'true');
  for (const name of ['Analítica', 'Academy', 'Logística', 'Fábrica y proveedores']) {
    expect(screen.getByRole('button', { name: new RegExp(`^${name}`) })).toBeDisabled();
  }
  expect(screen.queryByRole('button', { name: /Captura y auditoría/ })).not.toBeInTheDocument();
  expect(screen.getAllByText('Próximamente')).toHaveLength(4);
  // Un servicio disponible abre su ruta.
  fireEvent.click(screen.getByRole('button', { name: 'Producto' }));
  expect(navigate).toHaveBeenCalledWith('/espacio/producto', undefined);
});
it('el menú muestra Monitor con el icono del inspector y abre la supervisión de la red', () => {
  setUi({ servicesOpen: true });
  render(<MemoryRouter><ServicesMenu trigger={{ current: null }} /></MemoryRouter>);
  const monitor = screen.getByRole('link', { name: 'Abrir Monitor, supervisión de la red y los sistemas' });
  expect(monitor).toHaveTextContent('Monitor');
  expect(monitor).toHaveAttribute('href', 'https://argos-dev.uonify.com/');
  expect(screen.queryByRole('link', { name: /Abrir Sistemas/ })).not.toBeInTheDocument();
  // El icono es decorativo: la etiqueta del enlace ya lo nombra.
  const icono = monitor.querySelector('img');
  expect(icono).toHaveAttribute('src', '/assets/product-icons/auditoria.png');
  expect(icono).toHaveAttribute('alt', '');
});
it('el menú abre Ecommerce dentro de Espacios', () => {
  const navigate = vi.fn(); workspaceRefs.navigate = navigate;
  setUi({ servicesOpen: true });
  render(<MemoryRouter><ServicesMenu trigger={{ current: null }} /></MemoryRouter>);
  const ecommerce = screen.getByRole('button', { name: 'Ecommerce' });
  expect(ecommerce).toHaveTextContent('Ecommerce');
  fireEvent.click(ecommerce);
  expect(navigate).toHaveBeenCalledWith('/espacio/ecommerce/resumen', undefined);
  const icono = ecommerce.querySelector('img');
  expect(icono).toHaveAttribute('src', '/assets/product-icons/ecommerce.png');
  expect(icono).toHaveAttribute('alt', '');
});
it('mientras se prepara la cuenta, el menú no ofrece abrir aplicaciones externas', () => {
  setUi({ servicesOpen: true });
  render(<MemoryRouter><ServicesMenu trigger={{ current: null }} preparing /></MemoryRouter>);
  expect(screen.queryByRole('link', { name: /Abrir Monitor|Abrir Ecommerce/ })).not.toBeInTheDocument();
});
it('Nexus consulta el estado real y ofrece configurar Google', async () => {
  vi.spyOn(api, 'get').mockResolvedValue({ accountEmail: 'owner@example.test', googleCloud: 'disconnected', drive: 'disconnected', projectReady: false });
  render(<QueryClientProvider client={new QueryClient()}><LiveNexus /></QueryClientProvider>);
  expect(await screen.findByText('Google Cloud')).toBeInTheDocument();
  expect(screen.getByText('Google Drive')).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Conectar Google Cloud' })).toBeInTheDocument();
  expect(api.get).toHaveBeenCalledWith('/uony/services');
});
it('Producto tiene su entrada sin presentar acciones simuladas como reales', () => {
  render(<LiveServiceView service="producto" />);
  expect(screen.getByRole('heading', { name: 'Producto' })).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Pedírselo a Uony' })).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: /publicar/i })).not.toBeInTheDocument();
});

it('un servicio sin vista propia muestra su página con capacidades y vuelve al chat', () => {
  render(<LiveServiceView service="logistica" />);
  expect(screen.getByRole('heading', { name: 'Logística', level: 1 })).toBeInTheDocument();
  expect(screen.getByText('Seguimiento de entregas')).toBeInTheDocument();
  expect(screen.queryByText(/preparando/i)).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Pedírselo a Uony' }));
});

it('Mi cuenta mantiene Eliminar cuenta aunque el estado de servicios falle o esté bloqueado', async () => {
  vi.spyOn(api, 'get').mockRejectedValue(new Error('account_deletion_pending'));
  render(<QueryClientProvider client={new QueryClient()}><LiveServices /></QueryClientProvider>);
  expect(await screen.findByRole('alert')).toHaveTextContent('No podemos comprobar tu cuenta.');
  expect(screen.getByRole('button', { name: 'Eliminar cuenta' })).toBeVisible();
});

it('la pestaña «GPSR por marca» monta el editor de marcas de la Configuración viva', async () => {
  vi.spyOn(api, 'get').mockImplementation(async (path: string) => (path.includes('brands') ? { brands: [] } : {}) as never);
  render(<QueryClientProvider client={new QueryClient()}><LiveServices /></QueryClientProvider>);
  fireEvent.click(screen.getByRole('button', { name: /GPSR por marca/ }));
  expect(await screen.findByRole('button', { name: 'Añadir marca' })).toBeInTheDocument();
  expect(screen.getByText('Datos de seguridad por marca')).toBeInTheDocument();
});

it('el lanzador permite abrir Ecommerce mientras se prepara Uony', () => {
  const navigate = vi.fn(); workspaceRefs.navigate = navigate;
  setUi({ servicesOpen: true });
  render(<MemoryRouter><ServicesMenu trigger={{ current: null }} preparing /></MemoryRouter>);
  fireEvent.click(screen.getByRole('button', { name: 'Ecommerce' }));
  expect(navigate).toHaveBeenCalledWith('/espacio/ecommerce/resumen', undefined);
});
