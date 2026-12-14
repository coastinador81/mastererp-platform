import { render, screen } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { ConversationConnection } from '../components/ConversationConnection';
import { connectionActionsOf } from '../model/connectionActions';

const identity = vi.hoisted(() => ({ account: 'owner@example.test' }));
vi.mock('@/modules/auth', () => ({ currentAccountEmail: () => identity.account, useSession: () => ({ user: { email: identity.account } }), AccountDeletionControl: () => null }));
vi.mock('@/modules/amazon', () => ({
  AmazonConversationConnection: ({ account }: { account: string }) => <section aria-label="Tarjeta Seller">{account}</section>,
  AmazonVendorConversationConnection: ({ account }: { account: string }) => <section aria-label="Tarjeta Vendor">{account}</section>,
}));

beforeEach(() => { identity.account = 'owner@example.test'; });
const mount = (account = identity.account) => render(<QueryClientProvider client={new QueryClient()}><ConversationConnection provider="amazon-vendor" account={account} /></QueryClientProvider>);

it('el asistente puede presentar la tarjeta de Amazon Vendor, sin órdenes ni rutas, aparte de la de Seller', () => {
  expect(connectionActionsOf([
    { provider: 'amazon-vendor', action: 'manage', url: 'https://untrusted.test' },
    { provider: 'amazon', action: 'manage' },
    { provider: 'amazon-vendor', action: 'disconnect' },
    { provider: 'vendor', action: 'manage' },
  ], 'assistant')).toEqual([{ provider: 'amazon-vendor', action: 'manage' }, { provider: 'amazon', action: 'manage' }]);
  expect(connectionActionsOf([{ provider: 'amazon-vendor', action: 'manage' }], 'user')).toBeUndefined();
});

it('pinta la tarjeta de proveedor y no la de Seller', () => {
  mount();
  expect(screen.getByRole('region', { name: 'Tarjeta Vendor' })).toHaveTextContent('owner@example.test');
  expect(screen.queryByRole('region', { name: 'Tarjeta Seller' })).not.toBeInTheDocument();
});

it('otra identidad no puede abrir los controles de proveedor', () => {
  mount('other@example.test');
  expect(screen.getByRole('status')).toHaveTextContent('Recupera tu sesión para gestionar esta conexión.');
  expect(screen.queryByRole('region', { name: 'Tarjeta Vendor' })).not.toBeInTheDocument();
});
