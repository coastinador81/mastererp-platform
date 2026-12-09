export const ECOMMERCE_ROOT = '/espacio/ecommerce';
export const ecommerceSections = {
  summary: 'resumen',
  orders: 'pedidos',
  preparation: 'preparacion',
  routes: 'rutas',
  nodes: 'nodos',
  payments: 'configuracion-tienda',
  delivery: 'entrega-por-tienda',
} as const;

export function ecommerceSectionPath(section: keyof typeof ecommerceSections): string {
  return ECOMMERCE_ROOT + '/' + ecommerceSections[section];
}

export function isEcommerceScreen(path: string): boolean {
  if (!path.startsWith(ECOMMERCE_ROOT + '/')) return false;
  const [section, detail, ...rest] = path.slice(ECOMMERCE_ROOT.length + 1).split('/');
  return Object.values(ecommerceSections).some(value => value === section)
    && rest.length === 0 && (detail === undefined || (Boolean(detail) && ['pedidos', 'preparacion', 'rutas'].includes(section)));
}
