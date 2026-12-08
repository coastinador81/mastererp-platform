import { Navigate } from 'react-router';
import type { RouteObject } from 'react-router';

export const workspaceRoutes: RouteObject[] = [{
  id: 'ecommerce',
  path: 'ecommerce',
  children: [
    { index: true, element: <Navigate to="pedidos" replace /> },
    {
      path: 'pedidos/:orderId?',
      HydrateFallback: () => <p className="product-pim-loading" role="status">Cargando pedidos…</p>,
      lazy: async () => ({ Component: (await import('./OrdersWorkspace')).OrdersWorkspace }),
    },
  ],
}];
