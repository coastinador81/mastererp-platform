import { render, screen } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router';
import { ConversationAccess } from '../components/ConversationAccess';
const fixture = vi.hoisted(() => ({ status: 'onboarding', access: 'subscription_required', read: vi.fn() }));
vi.mock('@/shared/api/config', () => ({ USE_MOCKS: false }));
vi.mock('@/modules/auth', () => ({ useSession: () => ({ status: fixture.status, user: { email: 'owner@example.test' } }) }));
vi.mock('@/modules/billing', () => ({ billingApi: { workspaceAccess: async () => { fixture.read(); return { status: fixture.access }; } } }));
function mount() {
  return render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><MemoryRouter><ConversationAccess><p>Compositor activo</p></ConversationAccess></MemoryRouter></QueryClientProvider>);
}
beforeEach(() => { fixture.status = 'onboarding'; fixture.access = 'subscription_required'; fixture.read.mockClear(); });
it('no monta el compositor ni pide facturación con alta incompleta', () => {
  mount();
  expect(screen.getByRole('button', { name: 'Configurar Uony' })).toBeVisible();
  expect(screen.queryByText('Compositor activo')).not.toBeInTheDocument();
  expect(fixture.read).not.toHaveBeenCalled();
});
it('tener perfil no sustituye el acceso verificado a la conversación', async () => {
  fixture.status = 'ready'; mount();
  expect(await screen.findByRole('button', { name: 'Configurar Uony' })).toBeVisible();
  expect(screen.queryByText('Compositor activo')).not.toBeInTheDocument();
});
it('monta el compositor cuando el servidor permite usar Uony', async () => {
  fixture.status = 'ready'; fixture.access = 'allowed'; mount();
  expect(await screen.findByText('Compositor activo')).toBeVisible();
});
