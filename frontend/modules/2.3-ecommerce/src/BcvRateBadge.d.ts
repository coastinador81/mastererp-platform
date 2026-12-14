import type { ComponentType } from 'react';
import type { StoreWorkspaceRuntime } from '../2.3.2-stores/src/storeWorkspace';
declare const Badge: ComponentType<{
  runtime: Pick<StoreWorkspaceRuntime, 'api' | 'tenant' | 'request'>;
  enabled?: boolean;
}>;
export default Badge;
