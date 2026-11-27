// Access tokens live only in memory. PKCE transaction data is one-use session storage.
const transactionKey = 'mastererp.dev.pkce';
const transactionBackupPrefix = 'mastererp.dev.pkce.';
const refreshKey = 'mastererp.dev.refresh';
let session = null;
let refreshing = null;
let completingLogin = null;

function authError(code, message, status = null) {
  const error = new Error(message);
  error.code = code;
  if (Number.isInteger(status)) error.status = status;
  return error;
}

function transactionBackupKey(state) { return transactionBackupPrefix + state; }

const cookiePrefix = 'mastererp_pkce_';

function saveCookie(state, value) {
  try {
    const maxAge = 300;
    document.cookie = `${cookiePrefix}${state}=${encodeURIComponent(value)}; max-age=${maxAge}; path=/; SameSite=Lax; Secure`;
  } catch {}
}

function readCookie(state) {
  if (!state) return null;
  try {
    const prefix = `${cookiePrefix}${state}=`;
    const entry = document.cookie.split('; ').find(c => c.startsWith(prefix));
    if (!entry) return null;
    return decodeURIComponent(entry.slice(prefix.length));
  } catch { return null; }
}

function consumeCookie(state) {
  const value=readCookie(state);
  if(value)document.cookie=`${cookiePrefix}${state}=; max-age=0; path=/; SameSite=Lax; Secure`;
  return value;
}

function clearTransactionCookies() {
  try {
    document.cookie.split('; ').forEach(c => {
      if (c.startsWith(cookiePrefix)) {
        const name = c.split('=')[0];
        document.cookie = `${name}=; max-age=0; path=/; SameSite=Lax; Secure`;
      }
    });
  } catch {}
}

function saveTransaction(transaction) {
  const value=JSON.stringify(transaction);
  sessionStorage.setItem(transactionKey,value);
  try { localStorage.setItem(transactionBackupKey(transaction.state),value); } catch {}
  saveCookie(transaction.state, value);
}

function readTransaction(state) {
  const raw=sessionStorage.getItem(transactionKey);
  let sessionTransaction=null;
  try { sessionTransaction=raw?JSON.parse(raw):null; } catch {}
  let backup=null;
  try {
    const key=transactionBackupKey(state||'');
    backup=localStorage.getItem(key);
  } catch {}
  const cookieRaw = readCookie(state);
  let cookieTransaction=null;
  try { cookieTransaction=cookieRaw?JSON.parse(cookieRaw):null; } catch {}
  try { console.debug('[pkce-diag]',{state:state?.slice(0,8),ss:!!sessionTransaction,ls:!!backup,cookie:!!cookieRaw}); } catch {}
  if(sessionTransaction?.state===state)return sessionTransaction;
  if(backup){ try { const t=JSON.parse(backup); if(t?.state===state)return t; } catch {} }
  return cookieTransaction;
}

function removeTransaction(state) {
  sessionStorage.removeItem(transactionKey);
  try { localStorage.removeItem(transactionBackupKey(state||'')); } catch {}
  consumeCookie(state);
}

function clearTransactionBackups() {
  try {
    for(let index=localStorage.length-1;index>=0;index--){
      const key=localStorage.key(index);
      if(key?.startsWith(transactionBackupPrefix))localStorage.removeItem(key);
    }
  } catch {}
  clearTransactionCookies();
}

async function authFetch(config, url, options) {
  const timeoutMs = Number(config.requestTimeoutMs || 0);
  if (!Number.isFinite(timeoutMs) || timeoutMs <= 0) return fetch(url, options);
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    return await fetch(url, {...options, signal: controller.signal});
  } catch (error) {
    if (controller.signal.aborted) throw new Error('La conexión está tardando demasiado. Intenta nuevamente.');
    throw error;
  } finally {
    clearTimeout(timer);
  }
}

function base64url(bytes) {
  return btoa(String.fromCharCode(...bytes)).replaceAll('+', '-').replaceAll('/', '_').replace(/=+$/, '');
}

export async function pkceChallenge(verifier) {
  return base64url(new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(verifier))));
}

export async function authorizationRequest(config, options = {}) {
  const verifier = base64url(crypto.getRandomValues(new Uint8Array(32)));
  const state = base64url(crypto.getRandomValues(new Uint8Array(32)));
  const url = new URL('/oauth2/authorize', config.loginBaseUrl);
  const params = {client_id: config.clientId, response_type: 'code',
    redirect_uri: config.callbackUrl, scope: config.scopes.join(' '), state,
    code_challenge: await pkceChallenge(verifier), code_challenge_method: 'S256'};
  if (options.identityProvider) params.identity_provider = options.identityProvider;
  if (options.screen === 'signup') params.lang = 'es';
  if (options.prompt === 'none' || options.prompt === 'login') params.prompt = options.prompt;
  url.search = new URLSearchParams(params).toString();
  return {url: url.href, verifier, state, createdAt: Date.now(), prompt: options.prompt || null};
}

export async function login(config, options = {}) {
  const selection = sessionStorage.getItem('mastererp.dev.selection');
  clearSession();
  if (selection) sessionStorage.setItem('mastererp.dev.selection', selection);
  const transaction = await authorizationRequest(config, options);
  saveTransaction({...transaction,clientId:config.clientId,callbackUrl:config.callbackUrl,
    returnHash:window.location.hash?.startsWith('#/')?window.location.hash:'#/'});
  window.location.assign(transaction.url);
}

async function exchangeLogin(config, href) {
  const callback = new URL(href);
  const callbackState=callback.searchParams.get('state');
  const transaction = readTransaction(callbackState);
  // Remove the authorization code even on failure. Tokens never enter URLs.
  window.history.replaceState(null, '', '/');
  let invalidReason=null;
  if(!transaction)invalidReason='pkce_transaction_missing';
  else if(callback.origin+callback.pathname!==config.callbackUrl)invalidReason='pkce_callback_mismatch';
  else if(callbackState!==transaction.state)invalidReason='pkce_state_mismatch';
  else if(transaction.clientId!==config.clientId)invalidReason='pkce_client_mismatch';
  else if(transaction.callbackUrl!==config.callbackUrl)invalidReason='pkce_redirect_mismatch';
  else if(!Number.isFinite(transaction.createdAt)||Date.now()-transaction.createdAt>300000||transaction.createdAt>Date.now())invalidReason='pkce_transaction_expired';
  if (invalidReason) {
    removeTransaction(callbackState);
    clearSession();
    throw authError(invalidReason, 'No se pudo validar el inicio de sesión. Vuelve a intentarlo.');
  }
  const providerError = callback.searchParams.get('error');
  if (providerError) {
    removeTransaction(callbackState);
    const error = new Error('El acceso no se completó.');
    error.code = providerError === 'login_required' && transaction.prompt === 'none'
      ? 'silent_login_required' : 'oauth_access_failed';
    throw error;
  }
  const code = callback.searchParams.get('code');
  if (!code) {
    removeTransaction(callbackState);
    throw authError('authorization_code_missing', 'El acceso no se completó.');
  }
  const result = await authFetch(config, new URL('/oauth2/token', config.loginBaseUrl), {
    method: 'POST', credentials: 'omit', cache: 'no-store',
    headers: {'Content-Type': 'application/x-www-form-urlencoded'},
    body: new URLSearchParams({grant_type: 'authorization_code', client_id: config.clientId,
      redirect_uri: config.callbackUrl, code, code_verifier: transaction.verifier})});
  if (!result.ok) {
    removeTransaction(callbackState);
    throw authError('token_exchange_rejected', 'No se pudo completar el acceso.', result.status);
  }
  let body;
  try { body = await result.json(); }
  catch {
    removeTransaction(callbackState);
    throw authError('token_response_invalid', 'Respuesta de acceso no válida.');
  }
  if (body.token_type !== 'Bearer' || typeof body.access_token !== 'string' || typeof body.id_token !== 'string' || typeof body.refresh_token !== 'string' ||
      !Number.isFinite(body.expires_in) || body.expires_in <= 0 || body.expires_in > 3600) {
    removeTransaction(callbackState);
    throw authError('token_response_invalid', 'Respuesta de acceso no válida.');
  }
  removeTransaction(callbackState);
  session = {accessToken: body.access_token, idToken: body.id_token,
    expiresAt: Date.now() + body.expires_in * 1000};
  sessionStorage.setItem(refreshKey, JSON.stringify({refreshToken:body.refresh_token,
    clientId:config.clientId,callbackUrl:config.callbackUrl,createdAt:Date.now()}));
  if (transaction.returnHash?.startsWith('#/')) window.history.replaceState(null, '', '/' + transaction.returnHash);
  sessionStorage.setItem('mastererp.dev.returning', 'true');
}

export function completeLogin(config, href = window.location.href) {
  if(completingLogin)return completingLogin;
  completingLogin=exchangeLogin(config,href).finally(()=>{completingLogin=null;});
  return completingLogin;
}

export async function restoreSession(config) {
  let saved=null;try{saved=JSON.parse(sessionStorage.getItem(refreshKey)||'null');}catch{}
  if(!saved || typeof saved.refreshToken!=='string' || saved.clientId!==config.clientId || saved.callbackUrl!==config.callbackUrl){clearSession();return false;}
  if(refreshing)return refreshing;
  refreshing=(async()=>{
    const result=await authFetch(config,new URL('/oauth2/token',config.loginBaseUrl),{method:'POST',credentials:'omit',cache:'no-store',
      headers:{'Content-Type':'application/x-www-form-urlencoded'},body:new URLSearchParams({grant_type:'refresh_token',client_id:config.clientId,refresh_token:saved.refreshToken})});
    if(!result.ok){clearSession();return false;}
    const body=await result.json();
    if(body.token_type!=='Bearer'||typeof body.access_token!=='string'||!Number.isFinite(body.expires_in)||body.expires_in<=0||body.expires_in>3600){clearSession();return false;}
    session={accessToken:body.access_token,idToken:typeof body.id_token==='string'?body.id_token:null,expiresAt:Date.now()+body.expires_in*1000};
    if(typeof body.refresh_token==='string'&&body.refresh_token)sessionStorage.setItem(refreshKey,JSON.stringify({...saved,refreshToken:body.refresh_token,rotatedAt:Date.now()}));
    return true;
  })().finally(()=>{refreshing=null;});
  return refreshing;
}

export function hasStoredSession(config) {
  try {
    const saved=JSON.parse(sessionStorage.getItem(refreshKey)||'null');
    return typeof saved?.refreshToken==='string'&&saved.clientId===config.clientId&&saved.callbackUrl===config.callbackUrl;
  } catch { return false; }
}

export function clearSession() {
  session = null;
  sessionStorage.removeItem(transactionKey);
  clearTransactionBackups();
  sessionStorage.removeItem(refreshKey);
  sessionStorage.removeItem('mastererp.dev.returning');
  sessionStorage.removeItem('mastererp.dev.selection');
}

export function logout(config) {
  clearSession();
  const url = new URL('/logout', config.loginBaseUrl);
  url.search = new URLSearchParams({client_id: config.clientId, logout_uri: config.logoutUrl}).toString();
  window.location.assign(url.href);
}

export async function loadSpaces(config) {
  if (!session || session.expiresAt <= Date.now()) {
    clearSession();
    throw new Error('Inicia sesión para consultar tus espacios.');
  }
  const result = await fetch(config.apiUrl + '/v1/uonify/spaces', {cache: 'no-store', credentials: 'omit',
    headers: {Authorization: 'Bearer ' + session.accessToken}});
  if (!result.ok) {
    if (result.status === 401) clearSession();
    if (result.status === 403) throw new Error('Tu identidad todavía no tiene acceso asignado en MasterERP.');
    throw new Error('La consulta de espacios todavía no está disponible.');
  }
  const body = await result.json();
  if (!Array.isArray(body.spaces) || body.spaces.some(s => typeof s.id !== 'string' || typeof s.name !== 'string')) {
    throw new Error('No se pudo validar la lista de espacios.');
  }
  return body.spaces;
}


export class ApiError extends Error {
  constructor(status, code, message = code) { super(message); this.status = status; this.code = code; }
}

export function sessionExpiresAt() { return session?.expiresAt || 0; }

export function identityToken() {
  if (!session || session.expiresAt <= Date.now() || !session.idToken) return null;
  return session.idToken;
}

export async function authorizedFetch(url, options = {}) {
  if (!session || session.expiresAt <= Date.now()) {
    clearSession();
    throw new ApiError(401, 'session_expired');
  }
  const response = await fetch(url, {...options, cache:'no-store', credentials:'omit',
    headers:{...options.headers, Authorization:'Bearer ' + session.accessToken}});
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    if (response.status === 401) clearSession();
    throw new ApiError(response.status, body.error?.code || body.error || 'request_failed', body.error?.message);
  }
  return body;
}

export async function authorizedIdentityFetch(url, options = {}) {
  if (!session || session.expiresAt <= Date.now() || !session.idToken) {
    clearSession();
    throw new ApiError(401, 'session_expired');
  }
  const response = await fetch(url, {...options, cache:'no-store', credentials:'omit',
    headers:{...options.headers, Authorization:'Bearer ' + session.idToken}});
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    if (response.status === 401) clearSession();
    throw new ApiError(response.status, body.error?.code || body.error || 'request_failed', body.error?.message);
  }
  return body;
}
