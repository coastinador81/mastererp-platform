import { clearSession } from '../../../shared/auth/cognito.mjs';
import { ecommerceWorkspaceDestination } from './workspace-entry.mjs';

try { clearSession(); } catch { /* Storage restrictions must not prevent navigation. */ }
window.location.replace(ecommerceWorkspaceDestination(window.location.hash));
