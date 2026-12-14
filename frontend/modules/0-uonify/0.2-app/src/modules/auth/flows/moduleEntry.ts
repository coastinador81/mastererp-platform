import { isServiceId, servicePath } from '@/modules/workspace';
import { readKey, removeKey, STORAGE_KEYS } from '../model/storage';
import { navigation } from './navigation';

/** Pending navigation is not an entitlement; each destination checks its access. */
export function openPendingModule(): boolean {
  const service = readKey(STORAGE_KEYS.pendingService);
  if (!isServiceId(service)) return false;
  removeKey(STORAGE_KEYS.pendingService);
  navigation.go(servicePath(service), { replace: true });
  return true;
}

/** A generic login without an AI request opens the application launcher. */
export function openApplicationsEntry(): boolean {
  if (readKey(STORAGE_KEYS.pendingPrompt)?.trim()) return false;
  navigation.go('/espacio/aplicaciones', { replace: true });
  return true;
}
