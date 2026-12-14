import { act, render, screen } from '@testing-library/react';
import { createEcommerceCache } from './workspaceCache';
import Summary from '../../../../../2.3-ecommerce/src/EcommerceSummary.jsx';

const context = { modules: ['erp.operations'], permissions: ['operations.orders.read', 'operations.preparation.read'] };
const order = {
  id: 'order-1', number: 'ORD-001', status: 'CONFIRMED', created_at: '2026-12-09T12:00:00Z',
  items: [], total: 50, currency: 'USD',
};

test('muestra pedidos antes de terminar preparación y reutiliza el resumen reciente al volver', async () => {
  let finishPreparation!: (result: unknown) => void;
  const preparation = new Promise(resolve => { finishPreparation = resolve; });
  const request = vi.fn((url: string) => url.includes('/preparations?') ? preparation : Promise.resolve({ items: [order] }));
  const runtime = { api: '/ecommerce', tenant: 'tenant', company: 'company', permissions: context.permissions, request };
  const cache = createEcommerceCache().summary;
  const summary = () => <Summary runtime={runtime} context={context} cache={cache} navigate={vi.fn()} />;

  const first = render(summary());
  expect(await screen.findByText('ORD-001')).toBeVisible();
  expect(screen.queryByText('Flujo de pedidos')).not.toBeInTheDocument();
  await act(() => finishPreparation({ items: [] }));
  expect(await screen.findByText('Flujo de pedidos')).toBeVisible();

  first.unmount();
  render(summary());
  expect(screen.getByText('ORD-001')).toBeVisible();
  expect(request).toHaveBeenCalledTimes(2);
});
