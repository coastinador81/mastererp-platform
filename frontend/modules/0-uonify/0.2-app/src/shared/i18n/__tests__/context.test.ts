import { applyContextLocale, resetLocaleContext, setLocale, getLocale, t } from '@/shared/i18n';

beforeEach(() => { localStorage.clear(); resetLocaleContext(); });
afterEach(() => { localStorage.clear(); resetLocaleContext(); });

it('aplica portugués desde el contexto autenticado y traduce el menú administrativo', () => {
  applyContextLocale('space-a', 'owner@example.test', 'pt-PT');
  expect(getLocale()).toBe('pt-PT');
  expect(t('ecommerce.orders')).toBe('Encomendas');
  expect(t('erp.selectCompany')).toBe('Selecione uma empresa');
});

it('respeta la preferencia individual sin compartirla con otra cuenta o espacio', () => {
  applyContextLocale('space-a', 'owner@example.test', 'pt-PT');
  setLocale('es-ES');
  applyContextLocale('space-a', 'owner@example.test', 'pt-PT');
  expect(getLocale()).toBe('es-ES');
  applyContextLocale('space-a', 'other@example.test', 'pt-PT');
  expect(getLocale()).toBe('pt-PT');
  applyContextLocale('space-b', 'owner@example.test', 'pt-PT');
  expect(getLocale()).toBe('pt-PT');
});

it('no convierte el idioma del tenant en preferencia global del dispositivo', () => {
  applyContextLocale('space-a', 'owner@example.test', 'pt-PT', 'es-VE');
  expect(getLocale()).toBe('es-VE');
  expect(localStorage.getItem('uonify.locale')).toBeNull();
  resetLocaleContext();
  expect(getLocale()).toBe('es-ES');
  applyContextLocale('space-a', undefined, 'en-US');
  expect(getLocale()).toBe('es-ES');
});
