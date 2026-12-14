import { openApplicationsEntry, openPendingModule } from '../flows/moduleEntry';
import { navigation } from '../flows/navigation';
import { STORAGE_KEYS } from '../model/storage';

vi.mock('@/modules/workspace', () => ({
  isServiceId: (id:string) => ['ecommerce','erp'].includes(id),
  servicePath: (id:string) => `/espacio/${id === 'ecommerce' ? 'ecommerce/resumen' : id}`,
}));
beforeEach(()=>sessionStorage.clear());
afterEach(()=>vi.restoreAllMocks());
it('el login genérico abre aplicaciones sin preparar IA',()=>{
  const go=vi.spyOn(navigation,'go').mockImplementation(()=>{});
  expect(openApplicationsEntry()).toBe(true);
  expect(go).toHaveBeenCalledWith('/espacio/aplicaciones',{replace:true});
});
it('una petición a Uony conserva la preparación y su texto',()=>{
  const go=vi.spyOn(navigation,'go').mockImplementation(()=>{});
  sessionStorage.setItem(STORAGE_KEYS.pendingPrompt,'Necesito ayuda de Uony');
  expect(openApplicationsEntry()).toBe(false);
  expect(go).not.toHaveBeenCalled();
  expect(sessionStorage.getItem(STORAGE_KEYS.pendingPrompt)).toBe('Necesito ayuda de Uony');
});
it('un módulo pedido antes del login conserva su destino',()=>{
  const go=vi.spyOn(navigation,'go').mockImplementation(()=>{});
  sessionStorage.setItem(STORAGE_KEYS.pendingService,'ecommerce');
  expect(openPendingModule()).toBe(true);
  expect(go).toHaveBeenCalledWith('/espacio/ecommerce/resumen',{replace:true});
});
