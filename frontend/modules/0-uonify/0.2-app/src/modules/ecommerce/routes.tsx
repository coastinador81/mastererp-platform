import type { RouteObject } from 'react-router';
import { ecommerceSections, isCatalogSection } from './navigation';

export const workspaceRoutes: RouteObject[] = [{
  id: 'ecommerce',
  path: 'ecommerce',
  HydrateFallback: () => <p className="product-pim-loading" role="status">Cargando Ecommerce…</p>,
  lazy: async () => ({ Component: (await import('./OrdersWorkspace')).OrdersWorkspace }),
  children: [
    { index: true, element: null },
    ...Object.entries(ecommerceSections).filter(([key]) => isCatalogSection(key))
      .map(([, path]) => ({ path: path + '/nuevo/alta', element: null })),
    ...Object.entries(ecommerceSections).map(([key, path]) => ({
      path: key === 'orders' ? path + '/:orderId?'
        : key === 'preparation' || key === 'routes' || isCatalogSection(key) ? path + '/:recordId?' : path,
      element: null,
    })),
  ],
}];
