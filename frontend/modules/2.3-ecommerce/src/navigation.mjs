export const operations = [
  ['summary', 'Resumen', 'summary'], ['orders', 'Pedidos', 'order'],
  ['preparation', 'Preparación', 'document'], ['routes', 'Rutas', 'route'],
  ['nodes', 'Nodos', 'location'], ['payments', 'Configuración de tienda', 'invoice'],
  ['delivery', 'Entrega por tienda', 'route'], ['translations', 'Traducciones', 'quote'],
];
export const catalog = [
  ['products', 'Productos', 'package'], ['categories', 'Categorías', 'order'],
  ['attributes', 'Atributos', 'quote'], ['brands', 'Marcas', 'quote'],
  ['suppliers', 'Proveedores', 'supplier'],
  ['inventory', 'Inventario', 'package'],
];

export const workspaceRoot = '/espacio/ecommerce';
export const workspaceSections = Object.freeze({
  summary: 'resumen', orders: 'pedidos', preparation: 'preparacion', routes: 'rutas',
  nodes: 'nodos', payments: 'configuracion-tienda', delivery: 'entrega-por-tienda', translations: 'traducciones',
  products: 'catalogo/productos', categories: 'catalogo/categorias',
  attributes: 'catalogo/atributos', brands: 'catalogo/marcas',
  suppliers: 'catalogo/proveedores', inventory: 'inventario',
});

export function workspaceHref(route, id) {
  const section = Object.hasOwn(workspaceSections, route) ? workspaceSections[route] : null;
  if (!section) return workspaceRoot + '/resumen';
  return workspaceRoot + '/' + section + (id ? '/' + encodeURIComponent(id) : '');
}
export const recordRoutes = Object.freeze([
  'orders', 'preparation', 'routes', 'nodes', 'inventory',
  ...Object.keys(workspaceSections).filter(key => workspaceSections[key].startsWith('catalogo/')),
]);
