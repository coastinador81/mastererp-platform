type NavigationEntry = readonly [route: string, label: string, icon: string];

export const operations: readonly NavigationEntry[];
export const catalog: readonly NavigationEntry[];
export const workspaceRoot: '/espacio/ecommerce';
export const workspaceSections: Readonly<Record<
  'summary' | 'orders' | 'preparation' | 'routes' | 'nodes' | 'payments' | 'delivery' | 'translations'
  | 'products' | 'categories' | 'attributes' | 'brands' | 'suppliers' | 'inventory', string>>;
export function workspaceHref(route: string, id?: string): string;
export const recordRoutes: readonly string[];
