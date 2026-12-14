import { api } from '@/shared/api/client';
import type { AmazonFlow, AmazonFlowStatus, AmazonState } from './amazonApi';

/** Igual que Seller, pero el servidor nunca envía el identificador del grupo de proveedor. */
export interface AmazonVendorState {
  connection: { status: 'disconnected' | 'connected'; connectedAt?: string };
  available: boolean;
  accessAllowed: boolean;
  setup: AmazonState['setup'];
}
export type VendorMarket = 'ES' | 'DE' | 'FR' | 'IT';
export interface VendorListing { market: VendorMarket; vendorCode: string; sku: string; productType: string; attributes: Record<string, unknown[]> }
export interface VendorListingIssue { code: string; message: string; severity: string; attributeNames: string[] }
export interface VendorListingResult { mode: 'validation' | 'publish'; market: VendorMarket; sku: string; status: 'VALID' | 'INVALID' | 'ACCEPTED'; issues: VendorListingIssue[]; requestId?: string | null }
export interface VendorProductType { name: string; displayName: string }
export interface VendorRequirements { productType: string; market: VendorMarket; required: { name: string; title: string }[] }
export interface VendorAmount { amount: number | string | null; unit: string | null }
export interface VendorOrder { purchaseOrderNumber: string; state: string; date: string; type: string; vendorCode: string | null; shipTo: string | null; items: { asin: string; vendorSku: string; quantity: VendorAmount | null; netCost: VendorAmount | null }[] }
export interface VendorShipment { shipmentId: string; type: string; reference: string; status: string; statusDate: string; created: string; vendorCode: string | null; shipTo: string | null; purchaseOrders: string[] }
export interface VendorLabel { sequence: number | null; format: string | null; carrier: string | null; trackingId: string | null; label: string | null }
export interface VendorLabelSet { created: string | null; reference: string | null; shipmentId: string | null; vendorCode: string | null; warehouse: string | null; shipTo: string | null; masterTrackingId: string | null; shipMode: string | null; total: number | null; labels: VendorLabel[] }
export interface VendorOrderStatus { purchaseOrderNumber: string; status: string; date: string | null; updated: string | null; vendorCode: string | null; shipTo: string | null;
  items: { line: string; asin: string | null; vendorSku: string | null; netCost: VendorAmount | null; confirmation: string | null; accepted: VendorAmount | null; rejected: VendorAmount | null; received: VendorAmount | null; receiveStatus: string | null; lastReceived: string | null }[] }
export interface VendorFeedRow { ean: string; sku: string; qty_on_hand: number; price: string; title?: string }
export interface VendorFeed { fileName: string; rows: number; content: string; sent: false }
export type VendorReportType = 'GET_VENDOR_SALES_REPORT' | 'GET_VENDOR_TRAFFIC_REPORT' | 'GET_VENDOR_INVENTORY_REPORT' | 'GET_VENDOR_NET_PURE_PRODUCT_MARGIN_REPORT' | 'GET_VENDOR_FORECASTING_REPORT';
export interface VendorReport { reportId: string; reportType: string; status: string; document?: { header: Record<string, unknown>; tables: Record<string, { total: number; rows: Record<string, unknown>[] }> } }
const base = '/connections/amazon-vendor';
const listings = `${base}/listings`;
const flowPath = (id: string) => `${base}/flows/${encodeURIComponent(id)}`;

export const amazonVendorApi = {
  state: (signal?: AbortSignal) => api.get<AmazonVendorState>(base, { signal }),
  start: () => api.post<AmazonFlow>(`${base}/start`, {}, { signal: AbortSignal.timeout(15_000) }),
  flow: (id: string) => api.get<AmazonFlowStatus>(flowPath(id), { signal: AbortSignal.timeout(10_000) }),
  cancel: (id: string) => api.delete(flowPath(id), { signal: AbortSignal.timeout(10_000) }),
  disconnect: () => api.delete(base),
  /** Amazon revisa la ficha (VALIDATION_PREVIEW) y no crea nada. */
  validate: (listing: VendorListing) => api.post<VendorListingResult>(`${listings}/validate`, listing, { signal: AbortSignal.timeout(45_000) }),
  productTypes: (market: VendorMarket, keywords: string) => api.get<{ productTypes: VendorProductType[] }>(`${listings}/product-types`, { params: { market, keywords }, signal: AbortSignal.timeout(30_000) }),
  purchaseOrders: (vendorCode: string, start: string, end: string) => api.get<{ orders: VendorOrder[]; nextToken: string | null }>(`${base}/purchase-orders`, { params: { vendorCode, start, end }, signal: AbortSignal.timeout(45_000) }),
  shipments: (start: string, end: string) => api.get<{ shipments: VendorShipment[]; nextToken: string | null }>(`${base}/shipments`, { params: { start, end }, signal: AbortSignal.timeout(45_000) }),
  labels: (start: string, end: string) => api.get<{ labels: VendorLabelSet[]; nextToken: string | null }>(`${base}/logistics/labels`, { params: { start, end }, signal: AbortSignal.timeout(45_000) }),
  orderStatus: (vendorCode: string, start: string, end: string) => api.get<{ orders: VendorOrderStatus[]; nextToken: string | null }>(`${base}/logistics/order-status`, { params: { vendorCode, start, end }, signal: AbortSignal.timeout(45_000) }),
  /** Prepara el fichero EDI de stock y precios (RETAIL_FEED). No lo envía a Amazon. */
  retailFeed: (vendorCode: string, rows: VendorFeedRow[]) => api.post<VendorFeed>(`${base}/edi/retail-feed/preview`, { vendorCode, currency: 'EUR', rows }, { signal: AbortSignal.timeout(30_000) }),
  createReport: (market: VendorMarket, reportType: VendorReportType, start: string, end: string) => api.post<{ reportId: string }>(`${base}/reports`, { market, reportType, start, end }, { signal: AbortSignal.timeout(45_000) }),
  report: (reportId: string) => api.get<VendorReport>(`${base}/reports/${encodeURIComponent(reportId)}`, { signal: AbortSignal.timeout(90_000) }),
  requirements: (market: VendorMarket, vendorCode: string, productType: string) => api.get<VendorRequirements>(`${listings}/product-types/${encodeURIComponent(productType)}`, { params: { market, vendorCode }, signal: AbortSignal.timeout(45_000) }),
};
