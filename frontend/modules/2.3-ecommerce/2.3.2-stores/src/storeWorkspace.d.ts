import type { Dispatch, SetStateAction } from 'react';

export interface StoreSummary {
  id: string;
  name: string;
}

export interface StoreWorkspaceRuntime {
  api: string;
  tenant: string;
  company: string;
  request: (url: string, options: RequestInit) => Promise<unknown>;
  permissions: string[];
  stores: StoreSummary[];
  store: string;
  setStores: Dispatch<SetStateAction<StoreSummary[]>>;
  selectStore: (id: string) => Promise<void>;
  refresh: () => Promise<void>;
}
