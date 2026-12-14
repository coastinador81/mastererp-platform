import type { ComponentType } from 'react';

declare const Orders: ComponentType<{
  runtime: { api: string; tenant: string; company: string; permissions: string[]; request?: (url: string, options: RequestInit) => Promise<unknown> };
  navigation?: {
    orderId?: string;
    href: (id: string) => string;
    open: (id: string) => void;
    close: () => void;
  };
}>;

export default Orders;
