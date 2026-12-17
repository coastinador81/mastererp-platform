import type { ProviderWorkspace } from '../NexusCatalog';
export interface StripeReturn { state: string; authorizationCode: string | null; error: string | null; flow: string }
export function readStripeReturn(currentLocation?: Pick<Location, 'search' | 'pathname' | 'hash'>, currentHistory?: Pick<History, 'replaceState'>): StripeReturn | null;
export function readStripeConnection(workspace: ProviderWorkspace): Promise<Record<string, unknown>>;
export function completeStripeOnboarding(workspace: ProviderWorkspace, returned: StripeReturn): Promise<Record<string, unknown>>;
