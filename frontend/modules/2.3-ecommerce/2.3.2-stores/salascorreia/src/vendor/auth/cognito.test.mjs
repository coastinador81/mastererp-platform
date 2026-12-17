import test from 'node:test';
import assert from 'node:assert/strict';
import {pkceChallenge, authorizationRequest, completeLogin, restoreSession, hasStoredSession, clearSession, loadSpaces} from './cognito.mjs';

const config = {clientId:'test-client',loginBaseUrl:'https://identity.invalid',
  callbackUrl:'https://dev.uonify.com/auth/callback',logoutUrl:'https://dev.uonify.com/',
  scopes:['openid','mastererp-dev/identity.spaces.read'],apiUrl:'https://api.invalid'};
// app-dev.uonify.com: alias de transición; conserva su propio callback mientras exista.
const alias = {...config,callbackUrl:'https://app-dev.uonify.com/auth/callback',logoutUrl:'https://app-dev.uonify.com/'};
const storage = entries => {
  const values=new Map(entries);
  return {get length(){return values.size;},getItem:key=>values.get(key)??null,
    setItem:(key,value)=>values.set(key,value),removeItem:key=>values.delete(key),
    key:index=>[...values.keys()][index]??null,values};
};

test('S256 matches RFC 7636 vector', async () => {
  assert.equal(await pkceChallenge('dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk'),
    'E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM');
});

test('public authorization-code request has random state and S256; no secret', async () => {
  const first=await authorizationRequest(config), second=await authorizationRequest(config);
  const url=new URL(first.url);
  assert.notEqual(first.state,second.state);
  assert.equal(url.searchParams.get('code_challenge_method'),'S256');
  assert.equal(url.searchParams.get('response_type'),'code');
  assert.equal(url.searchParams.has('client_secret'),false);
  assert.equal(url.searchParams.get('code_challenge'),await pkceChallenge(first.verifier));
});

test('silent authorization preserves PKCE and requests no interactive login', async () => {
  const request=await authorizationRequest(config,{prompt:'none'});
  const url=new URL(request.url);
  assert.equal(url.searchParams.get('prompt'),'none');
  assert.equal(url.searchParams.get('code_challenge_method'),'S256');
  assert.equal(request.prompt,'none');
});

test('signup uses the explicit registration endpoint', async () => {
  const request=await authorizationRequest(config,{screen:'signup'});
  const url=new URL(request.url);
  assert.equal(url.pathname,'/signup');
  assert.equal(url.searchParams.has('prompt'),false);
  assert.equal(url.searchParams.get('screen_hint'),'signup');
  assert.equal(url.searchParams.get('lang'),'es');
  assert.equal(url.searchParams.get('code_challenge_method'),'S256');
});

test('silent callback reports an expired login session without exchanging tokens', async () => {
  const store=new Map();
  globalThis.sessionStorage={getItem:key=>store.get(key)??null,setItem:(key,value)=>store.set(key,value),removeItem:key=>store.delete(key)};
  globalThis.window={history:{replaceState:()=>{}}};
  store.set('mastererp.dev.pkce',JSON.stringify({state:'silent-state',verifier:'test-verifier',
    createdAt:Date.now(),clientId:config.clientId,callbackUrl:config.callbackUrl,prompt:'none'}));
  let calls=0;globalThis.fetch=async()=>{calls++;return {ok:false}};
  await assert.rejects(completeLogin(config,config.callbackUrl+'?error=login_required&state=silent-state'),
    error=>error.code==='silent_login_required');
  assert.equal(calls,0);
});

test('callback validates state, consumes transaction, removes URL; tokens stay in memory', async () => {
  const store=new Map();
  globalThis.sessionStorage={getItem:k=>store.get(k)??null,setItem:(k,v)=>store.set(k,v),removeItem:k=>store.delete(k)};
  let cleaned=false;
  globalThis.window={history:{replaceState:()=>{cleaned=true;}}};
  let calls=0;
  globalThis.fetch=async (url,options)=>{
    calls++;
    assert.equal(options.credentials,'omit');
    assert.equal(options.body.get('code_verifier'),'test-verifier');
    return {ok:true,json:async()=>({token_type:'Bearer',access_token:'test-only-token',id_token:'test-only-id-token',refresh_token:'test-refresh',expires_in:900})};
  };
  const tx={state:'expected',verifier:'test-verifier',createdAt:Date.now(),
    clientId:config.clientId,callbackUrl:config.callbackUrl};
  store.set('mastererp.dev.pkce',JSON.stringify(tx));
  await assert.rejects(completeLogin(config,config.callbackUrl+'?code=test-code&state=wrong'));
  assert.equal(calls,0);
  assert.equal(store.size,0);
  store.set('mastererp.dev.pkce',JSON.stringify(tx));
  await completeLogin(config,config.callbackUrl+'?code=test-code&state=expected');
  assert.equal(calls,1);
  assert.equal(cleaned,true);
  assert.equal(store.get('mastererp.dev.returning'),'true');
  assert.match(store.get('mastererp.dev.refresh'),/test-refresh/);
  await assert.rejects(completeLogin(config,config.callbackUrl+'?code=replay&state=expected'));
  assert.equal(calls,1);
  clearSession();
  await assert.rejects(loadSpaces(config));
});

test('callback reports token endpoint rejection without exposing its response', async () => {
  const store=new Map();
  globalThis.sessionStorage={getItem:key=>store.get(key)??null,setItem:(key,value)=>store.set(key,value),removeItem:key=>store.delete(key)};
  globalThis.window={history:{replaceState:()=>{}}};
  store.set('mastererp.dev.pkce',JSON.stringify({state:'rejected-state',verifier:'test-verifier',
    createdAt:Date.now(),clientId:config.clientId,callbackUrl:config.callbackUrl}));
  globalThis.fetch=async()=>({ok:false,status:400,json:async()=>({error:'sensitive-provider-detail'})});
  await assert.rejects(completeLogin(config,config.callbackUrl+'?code=test-code&state=rejected-state'),
    error=>error.code==='token_exchange_rejected'&&error.status===400&&!error.message.includes('sensitive'));
});

test('callback reports malformed successful token response', async () => {
  const store=new Map();
  globalThis.sessionStorage={getItem:key=>store.get(key)??null,setItem:(key,value)=>store.set(key,value),removeItem:key=>store.delete(key)};
  globalThis.window={history:{replaceState:()=>{}}};
  store.set('mastererp.dev.pkce',JSON.stringify({state:'invalid-token-state',verifier:'test-verifier',
    createdAt:Date.now(),clientId:config.clientId,callbackUrl:config.callbackUrl}));
  globalThis.fetch=async()=>({ok:true,status:200,json:async()=>({token_type:'Bearer'})});
  await assert.rejects(completeLogin(config,config.callbackUrl+'?code=test-code&state=invalid-token-state'),
    error=>error.code==='token_response_invalid');
});

test('callback consumes a state-bound backup when session storage was lost during redirect', async () => {
  const sessionStore=storage(),localStore=storage();
  globalThis.sessionStorage=sessionStore;globalThis.localStorage=localStore;
  globalThis.window={location:{hash:'',assign:()=>{}},history:{replaceState:()=>{}}};
  const request=await authorizationRequest(config);
  sessionStore.setItem('mastererp.dev.pkce',JSON.stringify({...request,clientId:config.clientId,callbackUrl:config.callbackUrl}));
  localStore.setItem('mastererp.dev.pkce.'+request.state,sessionStore.getItem('mastererp.dev.pkce'));
  sessionStore.removeItem('mastererp.dev.pkce');
  globalThis.fetch=async()=>({ok:true,status:200,json:async()=>({token_type:'Bearer',access_token:'backup-access',
    id_token:'backup-id',refresh_token:'backup-refresh',expires_in:900})});
  await completeLogin(config,config.callbackUrl+'?code=test-code&state='+request.state);
  assert.equal(localStore.getItem('mastererp.dev.pkce.'+request.state),null);
  assert.match(sessionStore.getItem('mastererp.dev.refresh'),/backup-refresh/);
  clearSession();
});

test('callback consumes a cookie backup when both sessionStorage and localStorage were lost', async () => {
  const sessionStore=storage(),localStore=storage();
  const cookies=new Map();
  globalThis.sessionStorage=sessionStore;globalThis.localStorage=localStore;
  Object.defineProperty(globalThis,'document',{value:{get cookie(){return [...cookies.entries()].map(([k,v])=>`${k}=${v}`).join('; ');},set cookie(s){const[kv,...rest]=s.split(';');const[k,v]=kv.split('=');const expired=rest.some(p=>p.trim().startsWith('max-age=0'));expired?cookies.delete(k.trim()):cookies.set(k.trim(),v?.trim()??'');}},configurable:true});
  globalThis.window={location:{hash:'',assign:()=>{}},history:{replaceState:()=>{}}};
  const req=await authorizationRequest(config);
  const tx=JSON.stringify({...req,clientId:config.clientId,callbackUrl:config.callbackUrl});
  cookies.set('mastererp_pkce_'+req.state,encodeURIComponent(tx));
  globalThis.fetch=async()=>({ok:true,status:200,json:async()=>({token_type:'Bearer',access_token:'cookie-access',
    id_token:'cookie-id',refresh_token:'cookie-refresh',expires_in:900})});
  await completeLogin(config,config.callbackUrl+'?code=test-code&state='+req.state);
  assert.equal(cookies.has('mastererp_pkce_'+req.state),false);
  assert.match(sessionStore.getItem('mastererp.dev.refresh'),/cookie-refresh/);
  clearSession();
  delete globalThis.document;
});

test('space discovery uses bearer token and server list; failures never become mock spaces', async () => {
  const store=new Map();
  globalThis.sessionStorage={getItem:k=>store.get(k)??null,setItem:(k,v)=>store.set(k,v),removeItem:k=>store.delete(k)};
  globalThis.window={history:{replaceState:()=>{}}};
  store.set('mastererp.dev.pkce',JSON.stringify({state:'spaces-state',verifier:'test-verifier',
    createdAt:Date.now(),clientId:config.clientId,callbackUrl:config.callbackUrl}));
  globalThis.fetch=async()=>({ok:true,json:async()=>({token_type:'Bearer',access_token:'test-only-token',id_token:'test-only-id-token',refresh_token:'test-refresh',expires_in:900})});
  await completeLogin(config,config.callbackUrl+'?code=test-code&state=spaces-state');
  let spaces=[];
  globalThis.fetch=async(url,options)=>{
    assert.equal(url,config.apiUrl+'/v1/uonify/spaces');
    assert.equal(options.headers.Authorization,'Bearer test-only-token');
    assert.equal(options.cache,'no-store');
    return {ok:true,json:async()=>({spaces})};
  };
  assert.deepEqual(await loadSpaces(config),[]);
  spaces=[{id:'test-tenant-a',name:'A'},{id:'test-tenant-b',name:'B'}];
  assert.deepEqual(await loadSpaces(config),spaces);
  globalThis.fetch=async()=>({ok:false,status:404});
  await assert.rejects(loadSpaces(config),/no está disponible/);
  clearSession();
});

test('reload restores tokens with Cognito refresh and logout removes persistence', async () => {
  const store=new Map([['mastererp.dev.refresh',JSON.stringify({refreshToken:'saved-refresh',clientId:config.clientId,callbackUrl:config.callbackUrl,createdAt:Date.now()})]]);
  globalThis.sessionStorage={getItem:k=>store.get(k)??null,setItem:(k,v)=>store.set(k,v),removeItem:k=>store.delete(k)};
  assert.equal(hasStoredSession(config),true);
  globalThis.fetch=async(url,options)=>{
    assert.equal(new URL(url).pathname,'/oauth2/token');
    assert.equal(options.body.get('grant_type'),'refresh_token');
    assert.equal(options.body.get('refresh_token'),'saved-refresh');
    return {ok:true,json:async()=>({token_type:'Bearer',access_token:'restored-access',id_token:'restored-id',expires_in:900})};
  };
  assert.equal(await restoreSession(config),true);
  globalThis.fetch=async(url,options)=>{
    assert.equal(options.headers.Authorization,'Bearer restored-access');
    return {ok:true,json:async()=>({spaces:[{id:'tenant',name:'Tenant'}]})};
  };
  assert.equal((await loadSpaces(config))[0].id,'tenant');
  clearSession();
  assert.equal(hasStoredSession(config),false);
  assert.equal(store.has('mastererp.dev.refresh'),false);
});

test('refresh accepts an OAuth response without id token and persists token rotation', async () => {
  const store=new Map([['mastererp.dev.refresh',JSON.stringify({refreshToken:'old-refresh',clientId:config.clientId,callbackUrl:config.callbackUrl,createdAt:Date.now()})]]);
  globalThis.sessionStorage={getItem:key=>store.get(key)??null,setItem:(key,value)=>store.set(key,value),removeItem:key=>store.delete(key)};
  globalThis.fetch=async()=>({ok:true,json:async()=>({token_type:'Bearer',access_token:'rotated-access',refresh_token:'new-refresh',expires_in:900})});
  assert.equal(await restoreSession(config),true);
  assert.equal(JSON.parse(store.get('mastererp.dev.refresh')).refreshToken,'new-refresh');
  globalThis.fetch=async(url,options)=>{assert.equal(options.headers.Authorization,'Bearer rotated-access');return{ok:true,json:async()=>({spaces:[]})}};
  assert.deepEqual(await loadSpaces(config),[]);
  clearSession();
});

test('configured auth timeout aborts a stalled Cognito refresh', async () => {
  const timedConfig={...config,requestTimeoutMs:5};
  const store=new Map([['mastererp.dev.refresh',JSON.stringify({refreshToken:'saved-refresh',clientId:config.clientId,callbackUrl:config.callbackUrl,createdAt:Date.now()})]]);
  globalThis.sessionStorage={getItem:key=>store.get(key)??null,setItem:(key,value)=>store.set(key,value),removeItem:key=>store.delete(key)};
  globalThis.fetch=async(_url,{signal})=>new Promise((_resolve,reject)=>{
    signal.addEventListener('abort',()=>reject(new DOMException('Aborted','AbortError')));
  });
  await assert.rejects(restoreSession(timedConfig),/La conexión está tardando demasiado/);
  clearSession();
});

test('transition alias app-dev still completes login with its own callback', async () => {
  const store=new Map();
  globalThis.sessionStorage={getItem:k=>store.get(k)??null,setItem:(k,v)=>store.set(k,v),removeItem:k=>store.delete(k)};
  globalThis.window={history:{replaceState:()=>{}}};
  let redirect=null;
  globalThis.fetch=async(url,options)=>{
    redirect=options.body.get('redirect_uri');
    return {ok:true,json:async()=>({token_type:'Bearer',access_token:'alias-token',id_token:'alias-id-token',refresh_token:'alias-refresh',expires_in:900})};
  };
  store.set('mastererp.dev.pkce',JSON.stringify({state:'alias-state',verifier:'test-verifier',
    createdAt:Date.now(),clientId:alias.clientId,callbackUrl:alias.callbackUrl}));
  await completeLogin(alias,alias.callbackUrl+'?code=test-code&state=alias-state');
  assert.equal(redirect,'https://app-dev.uonify.com/auth/callback');
  clearSession();
});

test('callback arriving on another origin is rejected before any token exchange', async () => {
  const store=new Map();
  globalThis.sessionStorage={getItem:k=>store.get(k)??null,setItem:(k,v)=>store.set(k,v),removeItem:k=>store.delete(k)};
  globalThis.window={history:{replaceState:()=>{}}};
  let calls=0;
  globalThis.fetch=async()=>{calls++;return {ok:false,status:500};};
  store.set('mastererp.dev.pkce',JSON.stringify({state:'cross-state',verifier:'test-verifier',
    createdAt:Date.now(),clientId:config.clientId,callbackUrl:config.callbackUrl}));
  await assert.rejects(completeLogin(config,alias.callbackUrl+'?code=test-code&state=cross-state'));
  assert.equal(calls,0);
  assert.equal(store.size,0);
});

test('callback identifies a missing PKCE transaction without token exchange', async () => {
  const sessionStore=storage(),localStore=storage();
  globalThis.sessionStorage=sessionStore;globalThis.localStorage=localStore;
  globalThis.document={cookie:''};
  globalThis.window={history:{replaceState:()=>{}}};
  let calls=0;globalThis.fetch=async()=>{calls++;return{ok:false,status:500}};
  await assert.rejects(completeLogin(config,config.callbackUrl+'?code=test-code&state=missing-state'),
    error=>error.code==='pkce_transaction_missing');
  assert.equal(calls,0);
});

test('concurrent callback initialization exchanges a PKCE code only once', async () => {
  const sessionStore=storage(),localStore=storage();
  globalThis.sessionStorage=sessionStore;globalThis.localStorage=localStore;
  globalThis.document={cookie:''};globalThis.window={history:{replaceState:()=>{}}};
  const transaction={state:'concurrent-state',verifier:'test-verifier',createdAt:Date.now(),
    clientId:config.clientId,callbackUrl:config.callbackUrl};
  sessionStore.setItem('mastererp.dev.pkce',JSON.stringify(transaction));
  let calls=0;globalThis.fetch=async()=>{calls++;await new Promise(resolve=>setTimeout(resolve,5));return{ok:true,status:200,
    json:async()=>({token_type:'Bearer',access_token:'access',id_token:'identity',refresh_token:'refresh',expires_in:900})}};
  const href=config.callbackUrl+'?code=test-code&state=concurrent-state';
  await Promise.all([completeLogin(config,href),completeLogin(config,href)]);
  assert.equal(calls,1);
  clearSession();
});

test('Google requests account selection without changing PKCE or callback', async () => {
  const request=await authorizationRequest(config,{identityProvider:'Google',prompt:'select_account'});
  const url=new URL(request.url);
  assert.equal(url.searchParams.get('identity_provider'),'Google');
  assert.equal(url.searchParams.get('prompt'),'select_account');
  assert.equal(url.searchParams.get('redirect_uri'),config.callbackUrl);
  assert.equal(url.searchParams.get('code_challenge_method'),'S256');
  assert.equal(url.searchParams.get('code_challenge'),await pkceChallenge(request.verifier));
  assert.equal(url.searchParams.has('login_hint'),false);
});
