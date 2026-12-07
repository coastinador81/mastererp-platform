import { fireEvent, render, screen, within } from '@testing-library/react';
import { ConnectionsSection } from '../components/connections/ConnectionsSection';

vi.mock('../hooks/queries', () => ({
  useConnections: () => ({ isPending: false, isError: false, data: { chatgpt: {}, amazon: {} } }),
  useMfa: () => ({ isPending: false, data: { enabled: false } }),
}));
vi.mock('../hooks/useConnect', () => ({ useConnectionActions: () => ({}) }));
vi.mock('../components/connections/AmazonCard', () => ({ AmazonCard: () => null }));
vi.mock('../components/connections/ChatGptCard', () => ({ ChatGptCard: () => null }));

it('Shopify dice «Sin conectar» y «Conectar», sin solicitudes; al pulsar explica por qué aún no se puede y no guarda nada', () => {
  const stored = vi.spyOn(Storage.prototype, 'setItem');
  render(<ConnectionsSection />);
  const card = within(screen.getByRole('region', { name: /Shopify/ }));
  expect(card.getByText('Sin conectar')).toBeInTheDocument();
  expect(card.queryByRole('status')).not.toBeInTheDocument();
  const connect = card.getByRole('button', { name: 'Conectar Shopify' });
  fireEvent.click(connect);
  expect(card.getByRole('status')).toHaveTextContent('Shopify todavía no se puede conectar desde tu cuenta. Falta que Uonify termine de prepararlo; no tienes que hacer nada. Vuelve a intentarlo más adelante.');
  // El botón sigue ahí: es un conector como los demás, no una solicitud que se envía una vez.
  expect(card.getByRole('button', { name: 'Conectar Shopify' })).toBeEnabled();
  expect(screen.queryByText(/[Ss]olicit/)).not.toBeInTheDocument();
  expect(stored).not.toHaveBeenCalled();
  stored.mockRestore();
});
