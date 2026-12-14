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

it('lista las etiquetas de transporte y descarga el PDF sin enviar nada', async () => {
  const get = vi.spyOn(api, 'get').mockResolvedValue({ nextToken: null, labels: [{ created: '2026-12-01T10:00:00Z', reference: 'ARN1', shipmentId: 'S-1', vendorCode: '1Z9NZ',
    warehouse: 'MAD4', shipTo: 'MAD4', masterTrackingId: null, shipMode: null, total: 1, labels: [{ sequence: 1, format: 'PDF', carrier: 'UPS', trackingId: 'T1', label: 'JVBERi0x' }] }] });
  const post = vi.spyOn(api, 'post');
  const create = vi.fn(() => 'blob:etiqueta');
  Object.assign(URL, { createObjectURL: create, revokeObjectURL: vi.fn() });
  const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {});
  render(<AmazonVendorOperations />);
  await userEvent.click(screen.getByRole('tab', { name: 'Etiquetas' }));
  await userEvent.click(screen.getByRole('button', { name: 'Consultar en Amazon' }));
  expect(get).toHaveBeenCalledWith(`${base}/logistics/labels`, expect.anything());
  await userEvent.click(await screen.findByRole('button', { name: 'PDF 1 · UPS · T1' }));
  expect(create).toHaveBeenCalled();
  expect(click).toHaveBeenCalled();
  expect(post).not.toHaveBeenCalled();
});

it('enseña el estado de confirmación y recepción de cada línea', async () => {
  vi.spyOn(api, 'get').mockResolvedValue({ nextToken: null, orders: [{ purchaseOrderNumber: 'PO9', status: 'OPEN', date: null, updated: null, vendorCode: '1Z9NZ', shipTo: 'MAD4',
    items: [{ line: '1', asin: 'B0TEST0001', vendorSku: null, netCost: null, confirmation: 'ACCEPTED', accepted: { amount: 10, unit: 'Eaches' }, rejected: null,
      received: { amount: 4, unit: 'Eaches' }, receiveStatus: 'PARTIALLY_RECEIVED', lastReceived: null }] }] });
  render(<AmazonVendorOperations />);
  await userEvent.click(screen.getByRole('tab', { name: 'Estado de pedidos' }));
  await userEvent.type(screen.getByLabelText('Código de proveedor'), '1Z9NZ');
  await userEvent.click(screen.getByRole('button', { name: 'Consultar en Amazon' }));
  expect(await screen.findByText('Recibida en parte')).toBeVisible();
  expect(screen.getByText('Aceptada')).toBeVisible();
});

it('prepara el fichero EDI de stock y precios sin enviarlo', async () => {
  const post = vi.spyOn(api, 'post').mockResolvedValue({ fileName: 'RETAIL_FEED_1Z9NZ_20261211_01.TXT', rows: 1, sent: false,
    content: 'ISBN|EAN|VENDOR_STOCK_ID|TITLE|QTY_ON_HAND|LIST_PRICE_EXCL_TAX|LIST_PRICE_INCL_TAX|COST_PRICE|DISCOUNT|ISO_CURRENCY_CODE\n|8400000000017|UON-KIT-01|Kit|12|34.90|34.90|||EUR\n' });
  render(<AmazonVendorOperations />);
  await userEvent.click(screen.getByRole('tab', { name: 'Stock y precios (EDI)' }));
  const button = screen.getByRole('button', { name: 'Preparar fichero' });
  expect(button).toBeDisabled();
  await userEvent.type(screen.getByLabelText('Código de proveedor'), '1Z9NZ');
  await userEvent.type(screen.getByLabelText(/Productos/), '8400000000017;UON-KIT-01;12;34,90;Kit');
  await userEvent.click(button);
  expect(post).toHaveBeenCalledWith(`${base}/edi/retail-feed/preview`, { vendorCode: '1Z9NZ', currency: 'EUR',
    rows: [{ ean: '8400000000017', sku: 'UON-KIT-01', qty_on_hand: 12, price: '34,90', title: 'Kit' }] }, expect.anything());
  expect(await screen.findByText(/RETAIL_FEED_1Z9NZ_20261211_01.TXT: 1 productos. No se ha enviado a Amazon./)).toBeVisible();
});
