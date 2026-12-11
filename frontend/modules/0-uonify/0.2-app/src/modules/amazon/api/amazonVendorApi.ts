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
  requirements: (market: VendorMarket, vendorCode: string, productType: string) => api.get<VendorRequirements>(`${listings}/product-types/${encodeURIComponent(productType)}`, { params: { market, vendorCode }, signal: AbortSignal.timeout(45_000) }),
};
