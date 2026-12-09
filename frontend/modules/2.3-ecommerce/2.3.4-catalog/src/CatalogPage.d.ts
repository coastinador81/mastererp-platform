import type { ComponentType } from 'react';

export type CatalogLocation = { mode: 'list' | 'new' | 'invalid' } | { mode: 'view'; id: string };
export type CatalogRoute = 'products' | 'categories' | 'attributes' | 'brands' | 'suppliers';

declare const CatalogPage: ComponentType<{
  route: CatalogRoute;
  runtime: {
    api: string;
    tenant: string;
    company: string;
    permissions: string[];
    request: (url: string, options: RequestInit) => Promise<unknown>;
    companyProfile?: { base_currency_code?: string };
    financePricingAvailable?: boolean;
    invalidateReads?: () => void;
  };
  navigation?: {
    location: CatalogLocation;
    href: (route: CatalogRoute, id?: string | null, mode?: 'new' | 'view') => string;
    open: (href: string) => void;
  };
}>;

export default CatalogPage;
