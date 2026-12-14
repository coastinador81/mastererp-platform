import { cleanup, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { api, ApiError } from '@/shared/api/client';
import { AmazonVendorListingTest, exampleAttributes } from '../components/AmazonVendorListingTest';

const listings = '/connections/amazon-vendor/listings';
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

it('valida la ficha con Amazon sin publicar y muestra sus problemas', async () => {
  const post = vi.spyOn(api, 'post').mockResolvedValue({ mode: 'validation', market: 'DE', sku: 'UON-PRUEBA-01', status: 'INVALID', requestId: 'req-1',
    issues: [{ code: '90220', message: 'Falta la marca.', severity: 'ERROR', attributeNames: ['brand'] }] });
  render(<AmazonVendorListingTest />);
  const validate = screen.getByRole('button', { name: 'Validar con Amazon (sin publicar)' });
  expect(validate).toBeDisabled();
  await userEvent.selectOptions(screen.getByLabelText('Tienda'), 'DE');
  await userEvent.type(screen.getByLabelText('Código de proveedor'), '6w9mz');
  await userEvent.type(screen.getByLabelText('Tipo de producto'), 'watch');
  expect(screen.getByLabelText('Código de proveedor')).toHaveValue('6W9MZ');
  await userEvent.click(validate);
  expect(post).toHaveBeenCalledWith(`${listings}/validate`, {
    market: 'DE', vendorCode: '6W9MZ', sku: 'UON-PRUEBA-01', productType: 'WATCH', attributes: JSON.parse(exampleAttributes('DE')),
  }, expect.anything());
  expect(await screen.findByText('Ficha con problemas')).toBeVisible();
  expect(screen.getByText(/No se ha publicado nada/)).toBeVisible();
  expect(screen.getByText('Falta la marca.')).toBeVisible();
  expect(screen.queryByRole('button', { name: /Publicar/ })).not.toBeInTheDocument();
});

it('no envía atributos mal escritos y explica los errores del servidor', async () => {
  const post = vi.spyOn(api, 'post').mockRejectedValue(new ApiError(403, { error: 'vendor_code_denied', message: 'Amazon no deja usar ese código.' }));
  render(<AmazonVendorListingTest />);
  await userEvent.type(screen.getByLabelText('Código de proveedor'), '1Z9NZ');
  await userEvent.type(screen.getByLabelText('Tipo de producto'), 'WATCH');
  const box = screen.getByLabelText('Atributos de la ficha (JSON)');
  await userEvent.clear(box);
  await userEvent.type(box, 'no es json');
  await userEvent.click(screen.getByRole('button', { name: 'Validar con Amazon (sin publicar)' }));
  expect(await screen.findByRole('alert')).toHaveTextContent('Los atributos deben ser un objeto JSON');
  expect(post).not.toHaveBeenCalled();
  await userEvent.clear(box);
  await userEvent.paste('{"item_name":[{"value":"x"}]}');
  await userEvent.click(screen.getByRole('button', { name: 'Validar con Amazon (sin publicar)' }));
  expect(await screen.findByRole('alert')).toHaveTextContent('Amazon no deja usar ese código.');
});
