import type { RouteObject } from 'react-router';

export const workspaceRoutes: RouteObject[] = [{
  id: 'ecommerce',
  path: 'ecommerce',
  HydrateFallback: () => <p className="product-pim-loading" role="status">Cargando Ecommerce…</p>,
  lazy: async () => ({ Component: (await import('./OrdersWorkspace')).OrdersWorkspace }),
  children: [
    { index: true, element: null },
    { path: 'pedidos/:orderId?', element: null },
    ...['resumen', 'preparacion/:recordId?', 'rutas/:recordId?', 'nodos'].map(path => ({ path, element: null })),
  ],
}];
