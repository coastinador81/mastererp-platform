import authConfig from '../auth-config.json';
import { Alert, Platform } from 'react-native';
import {
  ApiError,
  completeLogin,
  hasStoredSession,
  identityToken,
  login,
  logout,
  restoreSession,
  sessionExpiresAt,
} from './vendor/auth/cognito.mjs';
import { assertStorefrontContext, storefrontConfig, storefrontScope } from './config';
import { fetchWithTimeout } from './request-timeout.mjs';
import { authReturnPathForLogin, safeAuthReturnPath } from './auth-return.mjs';

const browserAuthOrigin = typeof window !== 'undefined'
  && storefrontConfig.tenant
  && window.location.hostname.toLocaleLowerCase('en-US') === storefrontConfig.hostDomain
  ? window.location.origin
  : '';
const effectiveAuthConfig = browserAuthOrigin ? {
  ...authConfig,
  callbackUrl: `${browserAuthOrigin}/auth/callback`,
  logoutUrl: `${browserAuthOrigin}/`,
} : authConfig;
const invitationKey = () => `mastererp.storefront.invitation:${storefrontScope()}`;
const returnKey = () => `mastererp.storefront.auth-return:${storefrontScope()}`;
let consumedReturnPath = '';

function rememberAuthReturn(destination?: string) {
  if (typeof window === 'undefined' || typeof sessionStorage === 'undefined') return;
  consumedReturnPath = '';
  sessionStorage.setItem(returnKey(), destination ? safeAuthReturnPath(destination) : authReturnPathForLogin(window.location, sessionStorage.getItem(returnKey())));
}

export function consumeAuthReturnPath() {
  if (consumedReturnPath) return consumedReturnPath;
  if (typeof sessionStorage === 'undefined') return '/';
  const path = safeAuthReturnPath(sessionStorage.getItem(returnKey()));
  sessionStorage.removeItem(returnKey());
  consumedReturnPath = path;
  return consumedReturnPath;
}

async function postStorefrontIdentity(path: string, body: Record<string, unknown>) {
  const token = identityToken();
  if (!token) return { ok: false, status: 401, code: 'session_expired' as const };
  const response = await fetchWithTimeout(fetch, `${storefrontConfig.api}${path}`, {
    method: 'POST',
    cache: 'no-store',
    credentials: 'omit',
    headers: {
      'Content-Type': 'application/json',
      'X-Tenant-Id': storefrontConfig.tenant,
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify(body),
  });
  const payload = await response.json().catch(() => ({}));
  const code = typeof payload?.error?.code === 'string' ? payload.error.code : 'request_failed';
  return { ok: response.ok, status: response.status, code };
}

export const isAuthenticated = () => sessionExpiresAt() > Date.now();
export function sessionEmail() {
  try {
    const payload = identityToken()?.split('.')[1];
    if (!payload) return '';
    const claims = JSON.parse(atob(payload.replace(/-/g, '+').replace(/_/g, '/')));
    return typeof claims.email === 'string' ? claims.email : '';
  } catch { return ''; }
}
const nativeAuthPending = () => {
  Alert.alert('Acceso desde la app', 'El acceso seguro de la app todavía requiere configurar el retorno de Cognito. Mientras tanto, inicia sesión desde tienda-dev.uonify.com.');
};
export const startLogin = (provider?: 'Google', destination?: string) => Platform.OS === 'web'
  ? (rememberAuthReturn(destination), login(effectiveAuthConfig, {
    ...(provider ? { identityProvider: provider } : {}),
    prompt: provider === 'Google' ? 'select_account' : 'login',
  }))
  : Promise.resolve(nativeAuthPending());
export const startRegistration = () => Platform.OS === 'web'
  ? (rememberAuthReturn(), login(effectiveAuthConfig, { screen: 'signup' }))
  : Promise.resolve(nativeAuthPending());
export const signOut = () => Platform.OS === 'web' ? logout(effectiveAuthConfig) : undefined;

export async function completeLoginIfNeeded() {
  if (typeof window === 'undefined') return false;
  assertStorefrontContext();
  if (window.location.pathname === '/auth/callback') {
    const callback = new URL(window.location.href);
    const oauthError = callback.searchParams.get('error');
    if (oauthError) {
      const description = callback.searchParams.get('error_description') || oauthError;
      window.history.replaceState(null, '', '/');
      throw new Error(`Cognito rechazó el acceso: ${description}`);
    }
  }
  const invitation = new URL(window.location.href).searchParams.get('invite');
  if (invitation) {
    sessionStorage.setItem(invitationKey(), invitation);
    window.history.replaceState(null, '', window.location.pathname + window.location.hash);
  }
  if (window.location.pathname === '/auth/callback') {
    await completeLogin(effectiveAuthConfig);
  } else if (!isAuthenticated()) {
    const hadStoredSession = hasStoredSession(effectiveAuthConfig);
    const restored = await restoreSession(effectiveAuthConfig);
    if ((hadStoredSession && !restored) || (restored && !identityToken())) {
      rememberAuthReturn();
      await login(effectiveAuthConfig, { prompt: 'none' });
      return false;
    }
  }
  const authenticated = isAuthenticated();
  const pendingInvitation = sessionStorage.getItem(invitationKey());
  if (authenticated && pendingInvitation) {
    const claim = await postStorefrontIdentity('/v1/storefront/identity/claim', {
      invitation_token: pendingInvitation,
      domain: storefrontConfig.domain,
    });
    if (!claim.ok) {
      throw new ApiError(claim.status, claim.code);
    }
    sessionStorage.removeItem(invitationKey());
  }
  if (authenticated && !pendingInvitation) {
    const register = await postStorefrontIdentity('/v1/storefront/identity/register', {
      domain: storefrontConfig.domain,
    });
    if (!register.ok && register.status !== 401 && register.status !== 403) {
      throw new ApiError(register.status, register.code);
    }
    if (!register.ok && (register.status === 401 || register.status === 403)) {
      sessionStorage.setItem(
        `mastererp.storefront.identity-hint:${storefrontScope()}`,
        register.status === 401
          ? 'Verifica tu correo en Cognito (email_verified) para usar checkout y tu perfil.'
          : 'No se pudo vincular tu cuenta con la tienda. Intenta cerrar sesión o contacta soporte.',
      );
    } else {
      sessionStorage.removeItem(`mastererp.storefront.identity-hint:${storefrontScope()}`);
    }
  }
  return authenticated;
}

export function identityRegistrationHint() {
  if (typeof sessionStorage === 'undefined') return '';
  return sessionStorage.getItem(`mastererp.storefront.identity-hint:${storefrontScope()}`) || '';
}
