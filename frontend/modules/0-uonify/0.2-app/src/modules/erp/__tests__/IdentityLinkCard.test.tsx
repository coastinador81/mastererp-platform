import { cleanup, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { api } from '@/shared/api/client';
import { IdentityLinkCard } from '../components/IdentityLinkCard';

const BASE = '/connections/erp/identity-link';
const ready = {
  status: 'ready', attemptId: 'a-verification',
  googleEmail: 'google@example.test', mastererpEmail: 'erp@example.test',
};
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

test('requires explicit confirmation after both proofs and only submits the attempt reference', async () => {
  vi.spyOn(api, 'get').mockResolvedValue(ready);
  const post = vi.spyOn(api, 'post').mockResolvedValue({ ...ready, status: 'linked' });
  const onLinked = vi.fn();
  render(<IdentityLinkCard service="ecommerce" onLinked={onLinked} />);
  const confirm = await screen.findByRole('button', { name: 'Confirmar vinculación' });
  expect(screen.getByText('Google: google@example.test')).toBeVisible();
  expect(screen.getByText('MasterERP: erp@example.test')).toBeVisible();
  expect(post).not.toHaveBeenCalled();
  await userEvent.click(confirm);
  expect(post).toHaveBeenCalledExactlyOnceWith(BASE + '/confirm', { attemptId: ready.attemptId });
  expect(onLinked).toHaveBeenCalledOnce();
  expect(await screen.findByText(/El nuevo login se habilitará por separado/)).toBeVisible();
});

test('a pending operation reconciles the same attempt instead of starting a new one', async () => {
  vi.spyOn(api, 'get').mockResolvedValue({ ...ready, status: 'uncertain' });
  const post = vi.spyOn(api, 'post').mockResolvedValue({ ...ready, status: 'linked' });
  render(<IdentityLinkCard service="erp" onLinked={vi.fn()} />);
  await userEvent.click(await screen.findByRole('button', { name: 'Comprobar resultado' }));
  expect(post).toHaveBeenCalledExactlyOnceWith(BASE + '/confirm', { attemptId: ready.attemptId });
  expect(screen.queryByRole('button', { name: 'Verificar y vincular mis cuentas' })).not.toBeInTheDocument();
});

test('a different Google identity reports the mismatch without confirming', async () => {
  vi.spyOn(api, 'get').mockResolvedValue({ status: 'failed', error: 'wrong_google_account' });
  const post = vi.spyOn(api, 'post');
  render(<IdentityLinkCard service="ecommerce" onLinked={vi.fn()} />);
  expect(await screen.findByRole('alert')).toHaveTextContent('Elige la misma cuenta Google');
  expect(screen.queryByRole('button', { name: 'Confirmar vinculación' })).not.toBeInTheDocument();
  expect(post).not.toHaveBeenCalled();
});

test('rejects a start destination outside the existing Google authorization endpoint', async () => {
  vi.spyOn(api, 'get').mockResolvedValue({ status: 'idle' });
  const post = vi.spyOn(api, 'post').mockResolvedValue({ authUrl: 'https://other.example.test/oauth' });
  render(<IdentityLinkCard service="ecommerce" onLinked={vi.fn()} />);
  await userEvent.click(await screen.findByRole('button', { name: 'Verificar y vincular mis cuentas' }));
  expect(post).toHaveBeenCalledExactlyOnceWith(BASE + '/start', { service: 'ecommerce' });
  expect(await screen.findByRole('alert')).toHaveTextContent('No se pudo iniciar la verificación');
});

test('cancellation does not confirm the remote link', async () => {
  vi.spyOn(api, 'get').mockResolvedValue(ready);
  const post = vi.spyOn(api, 'post').mockResolvedValue({ status: 'cancelled' });
  const onLinked = vi.fn();
  render(<IdentityLinkCard service="ecommerce" onLinked={onLinked} />);
  await userEvent.click(await screen.findByRole('button', { name: 'Cancelar' }));
  expect(post).toHaveBeenCalledExactlyOnceWith(BASE + '/cancel', { attemptId: ready.attemptId });
  expect(onLinked).not.toHaveBeenCalled();
});
