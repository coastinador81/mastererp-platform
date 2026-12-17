import type { NexusConnector } from './model/nexusCatalog';
export interface ProviderWorkspace {
  tenant: string;
  company: string;
  request: (path: string, options?: RequestInit) => Promise<unknown>;
}
export function ConnectorDialog(props: {
  item: NexusConnector;
  onClose?: () => void;
  canManage: boolean;
  workspace: ProviderWorkspace;
  eligibility: { status: string; value?: Record<string, unknown> };
  stripeConnection: Record<string, unknown> | null;
  onStripeConnectionChanged: (value: Record<string, unknown>) => void;
  paypalConnection?: Record<string, unknown>;
  onPayPalConnectionChanged?: (value: Record<string, unknown>) => void;
  ActionButton?: import('react').ComponentType<import('react').ButtonHTMLAttributes<HTMLButtonElement>>;
  embedded?: boolean;
}): import('react').ReactNode;
