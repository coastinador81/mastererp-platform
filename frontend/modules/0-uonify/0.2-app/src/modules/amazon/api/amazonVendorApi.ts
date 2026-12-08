import { api } from '@/shared/api/client';
import type { AmazonFlow, AmazonFlowStatus, AmazonState } from './amazonApi';

/** Igual que Seller, pero el servidor nunca envía el identificador del grupo de proveedor. */
export interface AmazonVendorState {
  connection: { status: 'disconnected' | 'connected'; connectedAt?: string };
  available: boolean;
  accessAllowed: boolean;
  setup: AmazonState['setup'];
}
const base = '/connections/amazon-vendor';
const flowPath = (id: string) => `${base}/flows/${encodeURIComponent(id)}`;

export const amazonVendorApi = {
  state: (signal?: AbortSignal) => api.get<AmazonVendorState>(base, { signal }),
  start: () => api.post<AmazonFlow>(`${base}/start`, {}, { signal: AbortSignal.timeout(15_000) }),
  flow: (id: string) => api.get<AmazonFlowStatus>(flowPath(id), { signal: AbortSignal.timeout(10_000) }),
  cancel: (id: string) => api.delete(flowPath(id), { signal: AbortSignal.timeout(10_000) }),
  disconnect: () => api.delete(base),
};
