import { cleanup, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { api, ApiError } from '@/shared/api/client';
import { AmazonVendorOperations } from '../components/AmazonVendorOperations';

const base = '/connections/amazon-vendor';
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

it('lee los pedidos de compra del código de proveedor, sin confirmar nada', async () => {
  const get = vi.spyOn(api, 'get').mockResolvedValue({ nextToken: null, orders: [{ purchaseOrderNumber: 'PO123', state: 'New', date: '2026-12-01T10:00:00Z', type: 'RegularOrder', vendorCode: '1Z9NZ', shipTo: 'MAD4',
    items: [{ asin: 'B0TEST0001', vendorSku: '840', quantity: { amount: 12, unit: 'Eaches' }, netCost: { amount: '9.50', unit: 'EUR' } }] }] });
  const post = vi.spyOn(api, 'post');
  render(<AmazonVendorOperations />);
  const button = screen.getByRole('button', { name: 'Consultar en Amazon' });
  expect(button).toBeDisabled();
  await userEvent.type(screen.getByLabelText('Código de proveedor'), '1z9nz');
  await userEvent.click(button);
  expect(get).toHaveBeenCalledWith(`${base}/purchase-orders`, expect.objectContaining({ params: expect.objectContaining({ vendorCode: '1Z9NZ' }) }));
  expect(await screen.findByText('PO123')).toBeVisible();
  expect(screen.getByText(/B0TEST0001 × 12 Eaches \(9.50 EUR\)/)).toBeVisible();
  expect(post).not.toHaveBeenCalled();
});

it('pide un informe y explica la falta de permiso en llano', async () => {
  vi.spyOn(api, 'post').mockRejectedValue(new ApiError(403, { error: 'amazon_vendor_permission', message: 'Amazon no da todavía este permiso a Uonify.' }));
  render(<AmazonVendorOperations />);
  await userEvent.click(screen.getByRole('tab', { name: 'Informes' }));
  await userEvent.click(screen.getByRole('button', { name: 'Pedir informe a Amazon' }));
  expect(await screen.findByRole('alert')).toHaveTextContent('Amazon no da todavía este permiso a Uonify.');
});

it('muestra las filas de un informe listo', async () => {
  vi.spyOn(api, 'post').mockResolvedValue({ reportId: 'R1' });
  vi.spyOn(api, 'get').mockResolvedValue({ reportId: 'R1', reportType: 'GET_VENDOR_SALES_REPORT', status: 'DONE',
    document: { header: {}, tables: { salesByAsin: { total: 1, rows: [{ asin: 'B0TEST0001', shippedUnits: 4 }] } } } });
  render(<AmazonVendorOperations />);
  await userEvent.click(screen.getByRole('tab', { name: 'Informes' }));
  await userEvent.click(screen.getByRole('button', { name: 'Pedir informe a Amazon' }));
  expect(await screen.findByText('salesByAsin: 1 filas')).toBeVisible();
  expect(screen.getByRole('cell', { name: 'B0TEST0001' })).toBeVisible();
});
