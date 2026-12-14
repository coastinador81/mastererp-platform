import { isManualWorkspacePath } from '../model/workspaceAccess';

it.each(['/espacio/aplicaciones', '/espacio/ecommerce/pedidos', '/espacio/erp', '/espacio/producto/abc', '/espacio/nexus', '/espacio/configuracion/cuenta'])('separa la ruta manual %s del chat', path => {
  expect(isManualWorkspacePath(path)).toBe(true);
});
it.each(['/espacio', '/espacio/', '/espacio-ajeno/erp', '/'])('no confunde %s con una aplicación manual', path => {
  expect(isManualWorkspacePath(path)).toBe(false);
});
