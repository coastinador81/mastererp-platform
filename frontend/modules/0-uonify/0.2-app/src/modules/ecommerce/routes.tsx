import type { RouteObject } from 'react-router';
import { ecommerceSections } from './navigation';

export const workspaceRoutes: RouteObject[] = [{
  id: 'ecommerce',
  path: 'ecommerce',
  HydrateFallback: () => <p className="product-pim-loading" role="status">Cargando Ecommerce…</p>,
  lazy: async () => ({ Component: (await import('./OrdersWorkspace')).OrdersWorkspace }),
  children: [
    { index: true, element: null },
    ...Object.entries(ecommerceSections).map(([key, path]) => ({
      path: key === 'orders' ? path + '/:orderId?'
        : key === 'preparation' || key === 'routes' ? path + '/:recordId?' : path,
      element: null,
    })),
  ],
}];
