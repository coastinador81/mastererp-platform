import { cleanup, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import TranslationConfiguration from '../../../../../2.3-ecommerce/2.3.2-stores/src/TranslationConfiguration.jsx';

afterEach(cleanup);

test('guarda únicamente idiomas y conserva la configuración de pago y la versión', async () => {
  const configuration = {currency: 'EUR', payments: {efectivo: true}, localization: {baseLocale: 'pt-PT', enabledLocales: ['pt-PT'], messages: {}}};
  const store = {id: 'salas', name: 'Salas Correia', version: 12, domain: 'salascorreia.pt', configuration};
  const request = vi.fn(async (_url: string, options: RequestInit) => options.method === 'PATCH' ? {...store, version: 13} : {items: [store]});
  const runtime = {api: '/api/ecommerce', tenant: 'tenant', company: 'company', store: 'salas', stores: [store], permissions: ['digital_sales.ecommerce.read', 'digital_sales.ecommerce.write'], request, selectStore: vi.fn(), setStores: vi.fn(), refresh: vi.fn(async () => {})};
  const user = userEvent.setup();
  render(<TranslationConfiguration runtime={runtime} />);
  await user.selectOptions(await screen.findByRole('combobox', {name: /Idioma base/}), 'es-ES');
  await user.click(screen.getByRole('button', {name: 'Guardar traducciones'}));
  await waitFor(() => expect(request.mock.calls.some(([, options]) => options.method === 'PATCH')).toBe(true));
  const options = request.mock.calls.find(([, options]) => options.method === 'PATCH')![1];
  const payload = JSON.parse(String(options.body));
  expect(payload.version).toBe(12);
  expect(Object.keys(payload.changes)).toEqual(['configuration']);
  expect(payload.changes.configuration.payments).toEqual(configuration.payments);
  expect(payload.changes.configuration.currency).toBe('EUR');
  expect(payload.changes.configuration.localization.baseLocale).toBe('es-ES');
  expect(payload.changes.configuration.localization.enabledLocales).toEqual(expect.arrayContaining(['es-ES', 'pt-PT']));
});
