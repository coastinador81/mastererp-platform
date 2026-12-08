import type { AmazonFlow, AmazonState } from '../api/amazonApi';

export function authorizationUrl(flow: AmazonFlow, loginUri: string): string {
  let url: URL;
  let expected: URL;
  try { url = new URL(flow.authUrl); expected = new URL(loginUri); }
  catch { throw new Error('No se ha podido abrir una autorización válida de Amazon.'); }
  // El gateway crea la cookie pública; el navegador no salta directamente a Amazon.
  if (expected.protocol !== 'https:' || expected.username || expected.password || expected.search || expected.hash
    || url.origin !== expected.origin || url.pathname !== expected.pathname || url.username || url.password || url.hash
    || [...url.searchParams.keys()].length !== 1 || !/^[A-Za-z0-9_-]{40,64}$/.test(url.searchParams.get('launch') ?? '')
    || typeof flow.flowId !== 'string' || !flow.flowId.trim() || flow.flowId.length > 256) {
    throw new Error('No se ha podido abrir una autorización válida de Amazon.');
  }
  return url.href;
}

export function amazonReady(state?: Pick<AmazonState, 'available' | 'setup'>): boolean {
  return Boolean(state?.available && state.setup?.httpsReady && state.setup.applicationReady && state.setup.credentialsReady && state.setup.loginUri && state.setup.redirectUri);
}

export const AMAZON_READY = 'Listo: Amazon Seller Central está conectado. Ya puedes seguir.';
export const AMAZON_UNAVAILABLE = 'Amazon Seller Central todavía no se puede conectar desde tu cuenta. Falta que Uonify termine de prepararlo; no tienes que hacer nada. Vuelve a intentarlo más adelante.';
/** Seller y Vendor comparten la sesión de Amazon: iniciar una conexión sustituye a la que estaba pendiente. */
export const AMAZON_REPLACED = 'Otra conexión de Amazon que has iniciado ha sustituido a esta. Puedes volver a conectar cuando quieras.';

export function amazonFlowError(code?: string): string {
  if (code === 'replaced') return AMAZON_REPLACED;
  if (code === 'cancelled') return 'La conexión se ha cancelado. Puedes volver a conectar Amazon cuando quieras.';
  if (code === 'access_denied') return 'No has concedido el permiso de Amazon. Puedes volver a intentarlo cuando quieras.';
  if (code === 'expired' || code === 'flow_expired') return 'La autorización ha caducado. Vuelve a conectar Amazon para empezar de nuevo.';
  if (code === 'account_mismatch' || code === 'seller_mismatch') return 'La cuenta de vendedor no coincide con la solicitud. Vuelve a empezar desde la cuenta correcta.';
  return 'No se ha completado la autorización de Amazon. Tu trabajo sigue en Uonify; puedes volver a intentarlo.';
}
