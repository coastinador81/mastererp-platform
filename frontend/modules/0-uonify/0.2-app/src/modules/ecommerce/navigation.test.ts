import { operations, catalog, workspaceHref } from '../../../../../2.3-ecommerce/src/navigation.mjs';
import { ecommerceSections, ECOMMERCE_ROOT, isEcommerceScreen } from './navigation';
import { workspaceRoutes } from './routes';

test('el router y el acceso a servicios cubren todas las capacidades de la navegación compartida',()=>{
  expect(new Set([...operations,...catalog].map(([route])=>route))).toEqual(new Set(Object.keys(ecommerceSections)));
  for(const [key,path] of Object.entries(ecommerceSections)){
    expect(isEcommerceScreen(workspaceHref(key))).toBe(true);
    expect(workspaceRoutes[0].children?.some(route=>route.path?.replace(/\/:\w+\?$/,'')===path)).toBe(true);
  }
  expect(isEcommerceScreen(ECOMMERCE_ROOT+'/inventario/product-1')).toBe(true);
  expect(isEcommerceScreen(ECOMMERCE_ROOT+'/nodos/node-1')).toBe(true);
  expect(isEcommerceScreen(ECOMMERCE_ROOT+'/inventario/product-1/extra')).toBe(false);
});

test('Traducciones queda inmediatamente después de Entrega por tienda', () => {
  const routes = operations.map(([route]) => route);
  expect(routes[routes.indexOf('delivery') + 1]).toBe('translations');
  expect(workspaceHref('translations')).toBe('/espacio/ecommerce/traducciones');
});
