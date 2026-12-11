// deploy_edge_config.mjs · Contrato de E4N1UCPZZ2F0 que aplica deploy_edge.mjs: constantes, la
// configuración prevista de la distribución y las copias sin secretos. Sin AWS ni salida: solo datos.
// Partido de deploy_edge.mjs (D3, 500 líneas) al añadir el retorno de Amazon (/integrations/amazon/*).
export const ACCOUNT = '277352717693';
export const DIST_ID = 'E4N1UCPZZ2F0';
export const ALIAS = 'ai-dev.uonify.com'; // la app de DEV (09-12-2026); dev.uonify.com es ya la web pública
export const BUCKET = 'uonify-dev-web-277352717693';
export const KVS_NAME = 'uonify-dev-gate';
export const KVS_KEYS = ['gate_cred_sha256', 'gate_hmac_key'];
export const FUNCTIONS = {
  default: { name: 'uonify-dev-gate-default', file: 'gate-default.js', comment: 'dev.uonify.com gate and rewrites (default behavior)' },
  api: { name: 'uonify-dev-gate-api', file: 'gate-api.js', comment: 'dev.uonify.com gate for /api/* and the voice WebSocket' },
};
export const ORIGIN_ID = 'uonify-dev-origin';
export const ORIGIN_DOMAIN = 'origin-dev.uonify.com';
export const EDGE_PARAM = '/uonify/dev/edge/origin-verify';
export const EDGE_REGION = 'eu-west-1';
export const EDGE_HEADER = 'X-Origin-Verify';
export const EDGE_RE = /^[A-Za-z0-9_-]{32,256}$/; // el formato que acepta uonify_secrets_render.py
export const API_PATH = '/api/*';
export const API_METHODS = ['GET', 'HEAD', 'OPTIONS', 'PUT', 'POST', 'PATCH', 'DELETE'];
// Retorno OAuth de Amazon (Seller y Vendor, AMZ-11): el gateway aislado de run_amazon_gateway.py, detrás
// del mismo origen y de la misma puerta que /api/* (gate-api: sin cookie de puerta, 401). Solo GET/HEAD:
// el gateway no acepta cuerpo. Mismas políticas que /api/* (sin caché; sin el Host del visor).
export const AMAZON_PATH = '/integrations/amazon/*';
export const AMAZON_METHODS = ['GET', 'HEAD'];
export const ORIGIN_PATHS = { [API_PATH]: API_METHODS, [AMAZON_PATH]: AMAZON_METHODS };
export const POLICIES = {
  cache: ['Managed-CachingDisabled', '4135ea2d-6df8-44a3-9df3-4b5a84be39ad'],
  origin: ['Managed-AllViewerExceptHostHeader', 'b689b0a8-53d0-40ab-baf2-68738e2966ac'],
};
// Cabeceras de seguridad para el visor (revisión adversaria del 08-11, SEG-F2): HSTS de 1 año SIN
// includeSubDomains (otros equipos usan subdominios de uonify.com), nosniff, sin marcos (el backend ya
// manda X-Frame-Options DENY en /api) y noindex (DEV no se indexa). Política propia, buscada por nombre.
export const HEADERS_POLICY_NAME = 'uonify-dev-security-headers';
export const HSTS_MAX_AGE = 31536000;
export const HEADERS_POLICY_PENDING = '«se crea con --apply»';
export const headersPolicyConfig = () => ({
  Name: HEADERS_POLICY_NAME,
  Comment: 'dev.uonify.com: HSTS 31536000 s sin subdominios, nosniff, sin marcos y noindex',
  SecurityHeadersConfig: {
    StrictTransportSecurity: { Override: true, IncludeSubdomains: false, Preload: false, AccessControlMaxAgeSec: HSTS_MAX_AGE },
    ContentTypeOptions: { Override: true },
    FrameOptions: { Override: true, FrameOption: 'DENY' },
  },
  CustomHeadersConfig: { Quantity: 1, Items: [{ Header: 'X-Robots-Tag', Value: 'noindex, nofollow', Override: true }] },
});
export const REDACTED = '__REDACTED__ ver SSM ' + EDGE_PARAM;
export const LEGAL_PAGES = ['privacidad', 'terminos'];
export const MAX_FUNCTION_BYTES = 10240;

export const clone = (value) => JSON.parse(JSON.stringify(value));
export const items = (list) => (list && list.Items) || [];

export function headersPolicyMatches(c) {
  const sec = (c && c.SecurityHeadersConfig) || {};
  const sts = sec.StrictTransportSecurity || {};
  const custom = items(c && c.CustomHeadersConfig);
  return sts.Override === true && sts.IncludeSubdomains === false && !sts.Preload && sts.AccessControlMaxAgeSec === HSTS_MAX_AGE
    && !!sec.ContentTypeOptions && sec.ContentTypeOptions.Override === true
    && !!sec.FrameOptions && sec.FrameOptions.Override === true && sec.FrameOptions.FrameOption === 'DENY'
    && custom.length === 1 && custom[0].Header === 'X-Robots-Tag' && custom[0].Value === 'noindex, nofollow' && custom[0].Override === true
    && !c.CorsConfig && items(c.RemoveHeadersConfig).length === 0;
}
export function configProblems(cfg) {
  const problems = [];
  if (!items(cfg.Aliases).includes(ALIAS)) problems.push(`no sirve ${ALIAS}`);
  if (cfg.CustomErrorResponses && cfg.CustomErrorResponses.Quantity > 0) problems.push('tiene respuestas de error personalizadas: convertirían los errores JSON de /api en HTML (quitarlas antes)');
  if (cfg.Staging || cfg.ContinuousDeploymentPolicyId) problems.push('está en despliegue continuo o es staging');
  if (cfg.OriginGroups && cfg.OriginGroups.Quantity > 0) problems.push('tiene grupos de origen');
  const d = cfg.DefaultCacheBehavior;
  const s3 = items(cfg.Origins).find((o) => o.Id === d.TargetOriginId);
  if (!s3 || !String(s3.DomainName).startsWith(BUCKET + '.s3.')) problems.push(`el comportamiento por defecto no va al bucket ${BUCKET}`);
  for (const o of items(cfg.Origins)) {
    if (o === s3) continue;
    if (o.Id !== ORIGIN_ID) problems.push(`origen inesperado «${o.Id}»`);
    else if (o.DomainName !== ORIGIN_DOMAIN) problems.push(`el origen ${ORIGIN_ID} apunta a ${o.DomainName}`);
  }
  for (const b of items(cfg.CacheBehaviors)) if (!(b.PathPattern in ORIGIN_PATHS)) problems.push(`comportamiento inesperado «${b.PathPattern}»`);
  if (d.LambdaFunctionAssociations && d.LambdaFunctionAssociations.Quantity > 0) problems.push('el comportamiento por defecto tiene Lambda@Edge');
  return problems;
}
export function buildConfig(cfg, live, policies, headerValue, headersPolicyId) {
  const next = clone(cfg);
  const origin = {
    Id: ORIGIN_ID,
    DomainName: ORIGIN_DOMAIN,
    OriginPath: '',
    CustomHeaders: { Quantity: 1, Items: [{ HeaderName: EDGE_HEADER, HeaderValue: headerValue }] },
    CustomOriginConfig: {
      HTTPPort: 80,
      HTTPSPort: 443,
      OriginProtocolPolicy: 'https-only',
      OriginSslProtocols: { Quantity: 1, Items: ['TLSv1.2'] },
      OriginReadTimeout: 60,
      OriginKeepaliveTimeout: 60,
    },
    ConnectionAttempts: 3,
    ConnectionTimeout: 10,
    OriginShield: { Enabled: false },
    OriginAccessControlId: '',
  };
  const origins = items(next.Origins);
  const i = origins.findIndex((o) => o.Id === ORIGIN_ID);
  if (i < 0) origins.push(origin);
  else origins[i] = { ...origins[i], ...origin, CustomOriginConfig: { ...origins[i].CustomOriginConfig, ...origin.CustomOriginConfig } };
  next.Origins = { Quantity: origins.length, Items: origins };

  const behaviors = items(next.CacheBehaviors);
  for (const [pattern, methods] of Object.entries(ORIGIN_PATHS)) {
    const behavior = {
      PathPattern: pattern,
      TargetOriginId: ORIGIN_ID,
      TrustedSigners: { Enabled: false, Quantity: 0 },
      TrustedKeyGroups: { Enabled: false, Quantity: 0 },
      ViewerProtocolPolicy: 'https-only', // con redirect-to-https un POST por http perdería el cuerpo
      AllowedMethods: { Quantity: methods.length, Items: methods, CachedMethods: { Quantity: 2, Items: ['GET', 'HEAD'] } },
      SmoothStreaming: false,
      Compress: false,
      LambdaFunctionAssociations: { Quantity: 0 },
      FunctionAssociations: { Quantity: 1, Items: [{ FunctionARN: live.api, EventType: 'viewer-request' }] },
      FieldLevelEncryptionId: '',
      CachePolicyId: policies.cache,
      OriginRequestPolicyId: policies.origin,
      ResponseHeadersPolicyId: headersPolicyId,
      GrpcConfig: { Enabled: false },
    };
    const j = behaviors.findIndex((b) => b.PathPattern === pattern);
    if (j < 0) {
      if (pattern === API_PATH) behaviors.unshift(behavior);
      else behaviors.push(behavior);
    } else {
      // Repetir el paso no cambia nada: se conservan los campos que añada el API (y el orden en que
      // devuelve los métodos); los de TTL heredados no pueden convivir con una política de caché.
      const old = behaviors[j];
      const merged = { ...old, ...behavior };
      for (const k of ['ForwardedValues', 'MinTTL', 'DefaultTTL', 'MaxTTL']) delete merged[k];
      const sameSet = (a, b) => a.length === b.length && a.every((x) => b.includes(x));
      const m = old.AllowedMethods || {};
      if (sameSet(items(m), methods) && sameSet(items(m.CachedMethods), ['GET', 'HEAD'])) merged.AllowedMethods = m;
      behaviors[j] = merged;
    }
  }
  next.CacheBehaviors = { Quantity: behaviors.length, Items: behaviors };

  const d = next.DefaultCacheBehavior;
  const fa = items(d.FunctionAssociations);
  const k = fa.findIndex((a) => a.EventType === 'viewer-request');
  const gate = { FunctionARN: live.default, EventType: 'viewer-request' };
  if (k >= 0) fa[k] = gate;
  else fa.unshift(gate);
  d.FunctionAssociations = { Quantity: fa.length, Items: fa };
  d.ResponseHeadersPolicyId = headersPolicyId;
  return next;
}

// Copia para comparar o enseñar: cada cabecera de origen se sustituye por una marca.
export function redactForDiff(cfg, edge) {
  const c = clone(cfg);
  for (const o of items(c.Origins)) for (const h of items(o.CustomHeaders)) {
    if (!edge) h.HeaderValue = '«secreto»';
    else if (h.HeaderValue === edge.value) h.HeaderValue = `«valor de SSM ${EDGE_PARAM} v${edge.version}${edge.all.length > 1 ? ', línea 2 de 2' : ''}»`;
    else if (edge.all.includes(h.HeaderValue)) h.HeaderValue = '«valor anterior de SSM, línea 1 de 2»';
    else h.HeaderValue = '«valor que ya no está en SSM»';
  }
  return c;
}
function keyed(list) {
  if (!Array.isArray(list) || !list.length || !list.every((x) => x && typeof x === 'object')) return null;
  for (const k of ['Id', 'PathPattern', 'EventType', 'HeaderName']) if (list.every((x) => typeof x[k] === 'string')) return k;
  return null;
}
export function diff(a, b, where, out) {
  const short = (v) => {
    const s = JSON.stringify(v);
    return s === undefined ? '(nada)' : s.length > 1500 ? s.slice(0, 1500) + '…' : s;
  };
  if (JSON.stringify(a) === JSON.stringify(b)) return out;
  const k = Array.isArray(a) && Array.isArray(b) ? keyed(a.concat(b)) : null;
  if (k) {
    const ma = new Map(a.map((x) => [x[k], x]));
    const mb = new Map(b.map((x) => [x[k], x]));
    for (const [id, x] of ma) if (!mb.has(id)) out.push(`- ${where}[${id}] = ${short(x)}`);
    for (const [id, x] of mb) {
      if (!ma.has(id)) out.push(`+ ${where}[${id}] = ${short(x)}`);
      else diff(ma.get(id), x, `${where}[${id}]`, out);
    }
    return out;
  }
  const isObj = (v) => v && typeof v === 'object' && !Array.isArray(v);
  if (isObj(a) && isObj(b)) {
    for (const key of new Set([...Object.keys(a), ...Object.keys(b)])) diff(a[key], b[key], where ? `${where}.${key}` : key, out);
    return out;
  }
  out.push(`~ ${where}: ${short(a)} → ${short(b)}`);
  return out;
}
export function redactForFile(cfg) {
  const c = clone(cfg);
  const list = [];
  for (const o of items(c.Origins)) for (const h of items(o.CustomHeaders)) {
    h.HeaderValue = REDACTED;
    list.push({ OriginId: o.Id, HeaderName: h.HeaderName });
  }
  return { config: c, list };
}
