import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { ErpConversationConnection } from '../components/ErpConversationConnection';
import { useMastererp } from '../hooks/useMastererp';

vi.mock('../components/ErpConnectionCard', () => ({ ErpConnectionCard: () => <section aria-label="Control de MasterERP" /> }));

const READY = 'Listo: ERP · Finanzas está conectado. Ya puedes seguir.';
const initial = useMastererp.getState();
const erp = (patch: Partial<typeof initial>) => act(() => useMastererp.setState(patch));
// Primero se desmonta: con la tarjeta montada, volver a «idle» lanzaría una comprobación real.
afterEach(() => { cleanup(); useMastererp.setState(initial, true); });

it('cuando termina de conectarse con la tarjeta abierta, dice «Listo» y se recoge', async () => {
  erp({ status: 'disconnected', message: null });
  render(<ErpConversationConnection />);
  expect(screen.getByText('Sin conectar')).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Gestionar ERP · Finanzas' }));
  expect(screen.getByRole('region', { name: 'Control de MasterERP' })).toBeInTheDocument();
  erp({ status: 'checking', message: 'Validando espacio y permisos…' });
  // Conectada, pero aún falta elegir empresa: sigue abierta.
  erp({ status: 'connected', message: 'Selecciona una empresa para trabajar con Finanzas.' });
  expect(screen.getByRole('region', { name: 'Control de MasterERP' })).toBeInTheDocument();
  expect(screen.queryByText(READY)).not.toBeInTheDocument();
  erp({ status: 'connected', message: null });
  expect(screen.getByText(READY)).toBeVisible();
  expect(screen.getByText('Conectado')).toBeVisible();
  expect(screen.queryByRole('region', { name: 'Control de MasterERP' })).not.toBeInTheDocument();
  await waitFor(() => expect(screen.getByRole('button', { name: 'Gestionar ERP · Finanzas' })).toHaveFocus());
  // Al volver a abrirla no arrastra el «Listo» anterior ni se recoge sola.
  fireEvent.click(screen.getByRole('button', { name: 'Gestionar ERP · Finanzas' }));
  expect(screen.getByRole('region', { name: 'Control de MasterERP' })).toBeInTheDocument();
  expect(screen.queryByText(READY)).not.toBeInTheDocument();
});

it('abrirla estando ya conectada no dice «Listo» ni la recoge', () => {
  erp({ status: 'connected', message: null });
  render(<ErpConversationConnection />);
  fireEvent.click(screen.getByRole('button', { name: 'Gestionar ERP · Finanzas' }));
  erp({ status: 'checking', message: 'Validando espacio y permisos…' });
  erp({ status: 'connected', message: null });
  expect(screen.getByRole('region', { name: 'Control de MasterERP' })).toBeInTheDocument();
  expect(screen.queryByText(READY)).not.toBeInTheDocument();
});
