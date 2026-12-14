import { fireEvent, render, screen, within } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { api } from '@/shared/api/client';
import { LiveNexus } from '../components/LiveNexus';
vi.mock('@/shared/api/config', () => ({ USE_MOCKS: false, API_BASE: '/api' }));
vi.mock('@/modules/auth', () => ({ currentAccountEmail: () => 'owner@example.test', useSession: () => ({ user: { email: 'owner@example.test' } }) }));
afterEach(() => vi.restoreAllMocks());
const mount = () => render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><LiveNexus /></QueryClientProvider>);
const networks = [
  { id: 'youtube', name: 'YouTube', status: 'app_pending' },
  { id: 'tiktok', name: 'TikTok', status: 'connected', account: 'Kheled', privateOnly: true },
  { id: 'instagram', name: 'Instagram', status: 'disconnected' },
];

it('las redes sociales salen en Nexus con su estado real y solo se conectan si la red aprobó la app', async () => {
  vi.spyOn(api, 'get').mockImplementation(async path => (path === '/connections/social' ? { networks } : { googleCloud: 'disconnected', drive: 'disconnected', projectReady: false }) as never);
  const post = vi.spyOn(api, 'post').mockResolvedValue({ authUrl: 'https://example.test/auth', flowId: 'f' } as never);
  vi.spyOn(window, 'open').mockReturnValue(null);
  mount();
  expect(await screen.findByText('En revisión por la red')).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Ver YouTube' }));
  let dialog = screen.getByRole('dialog');
  expect(within(dialog).getByText(/YouTube está revisando la app de Uonify/)).toBeInTheDocument();
  expect(within(dialog).queryByRole('button', { name: 'Conectar YouTube' })).not.toBeInTheDocument();
  fireEvent.click(within(dialog).getByRole('button', { name: 'Cerrar' }));
  fireEvent.click(screen.getByRole('button', { name: 'Ver TikTok' }));
  dialog = screen.getByRole('dialog');
  expect(within(dialog).getByText('Kheled')).toBeInTheDocument();
  expect(within(dialog).getByText(/se publican en privado/)).toBeInTheDocument();
  fireEvent.click(within(dialog).getByRole('button', { name: 'Cerrar' }));
  fireEvent.click(screen.getByRole('button', { name: 'Ver Instagram' }));
  fireEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Conectar Instagram' }));
  expect(post).toHaveBeenCalledWith('/connections/social/instagram/start', { popup: true });
});
