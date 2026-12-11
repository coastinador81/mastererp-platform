// deploy_edge_verify.mjs · verify de deploy_edge.mjs: de punta a punta por internet, solo GET y sin
// credenciales. Partido de deploy_edge.mjs (D3, 500 líneas) al añadir el retorno de Amazon.
import http from 'node:http';
import https from 'node:https';
import crypto from 'node:crypto';
import { ALIAS, API_PATH, AMAZON_PATH, EDGE_HEADER, EDGE_PARAM, ORIGIN_DOMAIN, HEADERS_POLICY_NAME, HSTS_MAX_AGE } from './deploy_edge_config.mjs';

function request(url, headers = {}) {
  return new Promise((resolve) => {
    const u = new URL(url);
    const lib = u.protocol === 'https:' ? https : http;
    const req = lib.request(u, { method: 'GET', agent: false, timeout: 20000, headers: { 'user-agent': 'uonify-deploy-edge-verify/1', ...headers } }, (res) => {
      let body = '';
      res.setEncoding('utf8');
      res.on('data', (chunk) => {
        if (body.length < 65536) body += chunk;
      });
      res.on('end', () => resolve({ status: res.statusCode, headers: res.headers, body }));
    });
    req.on('upgrade', (res, socket) => {
      socket.destroy();
      resolve({ status: 101, headers: res.headers, body: '' });
    });
    req.on('timeout', () => req.destroy(new Error('tiempo agotado')));
    req.on('error', (error) => resolve({ error: error.code || error.message }));
    req.end();
  });
}
const NAV = { 'sec-fetch-mode': 'navigate', 'sec-fetch-dest': 'document', 'sec-fetch-site': 'none', accept: 'text/html' };
const GATE_JSON = '{"error":"gate_required"}';
function apiDiagnosis(r) {
  if (r.error) return `sin respuesta (${r.error})`;
  if (r.status === 403 && /"forbidden"/.test(r.body)) return `nginx rechaza: ${EDGE_HEADER} falta o no coincide con ${EDGE_PARAM} (¿se cambió SSM sin uonify-secrets-sync en el host? ¿rotación a medias?)`;
  if (r.status === 403) return `403 de CloudFront: ¿falta el comportamiento ${API_PATH}?`;
  if (r.status === 401) return `gate-api no deja pasar /api/health (revisar OPEN)`;
  if (r.status === 502) return `CloudFront no consigue TLS con ${ORIGIN_DOMAIN}: ¿se reenvía el Host del visor?, ¿certificado caducado?, ¿DNS de ${ORIGIN_DOMAIN}?`;
  if (r.status === 503) return 'nginx responde pero el contenedor api no (caído o arrancando)';
  if (r.status === 504) return 'tiempo agotado hacia el origen: ¿instancia parada?, ¿security group?, ¿nginx caído?';
  return `respuesta inesperada ${r.status}`;
}
export async function verifyEdge({ base: baseUrl, httpUrl, gateSrc, apiSrc, say }) {
  const base = baseUrl.replace(/\/+$/, '');
  const source = gateSrc;
  const rootPublic = /var ROOT_PUBLIC = true;/.test(source);
  const nojs = /var LEGAL_NOJS = true;/.test(source);
  const apiOpen = /var API_OPEN = true;/.test(apiSrc);
  const wsKey = crypto.randomBytes(16).toString('base64');
  const checks = [
    ['/api/health → 200 (origen, TLS, Host y X-Origin-Verify)', () => request(base + '/api/health', { accept: 'application/json' }),
      (r) => (r.status === 200 && /"status"\s*:\s*"ok"/.test(r.body) ? ['OK'] : ['FALLO', apiDiagnosis(r)])],
    apiOpen
      ? ['/api/auth/session sin cookie → la API responde (API_OPEN: puerta de /api abierta por decisión del dueño)', () => request(base + '/api/auth/session', { accept: 'application/json' }),
        (r) => (r.status === 200 && /"authenticated"\s*:\s*false/.test(r.body) ? ['OK'] : ['FALLO', r.error || `llega ${r.status} ${String(r.body).slice(0, 80)}`])]
      : ['/api/auth/session sin cookie → 401 gate_required, sin WWW-Authenticate', () => request(base + '/api/auth/session', { accept: 'application/json' }),
        (r) => (r.status === 401 && r.body.trim() === GATE_JSON && !r.headers['www-authenticate'] ? ['OK'] : ['FALLO', r.error || `llega ${r.status} ${r.body.slice(0, 80)}`])],
    [`voz: handshake WebSocket /api/uony/live sin cookie → ${apiOpen ? 'lo decide la API, no la puerta (API_OPEN)' : '401 gate_required'}`, () => request(base + '/api/uony/live', {
      connection: 'Upgrade', upgrade: 'websocket', 'sec-websocket-key': wsKey, 'sec-websocket-version': '13', origin: 'https://' + ALIAS,
      'sec-fetch-mode': 'websocket', 'sec-fetch-dest': 'websocket', 'sec-fetch-site': 'same-origin',
    }), (r) => (apiOpen
      ? (!r.error && String(r.body).trim() !== GATE_JSON ? ['OK', `llega ${r.status}`] : ['FALLO', r.error || 'la puerta sigue respondiendo gate_required'])
      : (r.status === 401 && r.body.trim() === GATE_JSON ? ['OK'] : ['FALLO', r.error || `llega ${r.status}${r.status === 101 ? ': ¡el WebSocket se abre sin puerta!' : ''}`]))],
    [`retorno de Amazon: ${AMAZON_PATH.replace('*', 'health')} sin cookie → ${apiOpen ? 'lo responde el gateway' : '401 gate_required'}`, () => request(base + AMAZON_PATH.replace('*', 'health'), { accept: 'application/json' }),
      (r) => (apiOpen
        ? (r.status === 200 && /uonify-amazon-oauth/.test(r.body) ? ['OK'] : ['AVISO', r.error || `llega ${r.status}: ¿falta ${AMAZON_PATH} en CloudFront o el servicio amazon-gateway?`])
        : r.status === 401 && r.body.trim() === GATE_JSON ? ['OK']
          : r.status === 403 && !/"forbidden"/.test(r.body) ? ['AVISO', `CloudFront aún no tiene ${AMAZON_PATH} (distribution --apply)`]
            : ['FALLO', r.error || `llega ${r.status}`])],
    ['/espacio (navegación) sin cookie → 401 con reto Basic', () => request(base + '/espacio', NAV),
      (r) => (r.status === 401 && /^Basic realm="Uonify DEV"/.test(r.headers['www-authenticate'] || '') ? ['OK'] : ['FALLO', r.error || `llega ${r.status}`])],
    ['/espacio (subrecurso) sin cookie → 403 de la puerta, sin WWW-Authenticate', () => request(base + '/espacio', { 'sec-fetch-mode': 'cors', 'sec-fetch-dest': 'empty' }),
      (r) => (r.status === 403 && r.body === 'Acceso restringido.' && !r.headers['www-authenticate'] ? ['OK'] : ['FALLO', r.error || `llega ${r.status} ${String(r.body).slice(0, 60)}`])],
    ['/web/home-v22-propuesta/index.html → 200 (pública)', () => request(base + '/web/home-v22-propuesta/index.html', NAV),
      (r) => (r.status === 200 ? ['OK'] : ['FALLO', r.error || `llega ${r.status}`])],
    [`HSTS (${HSTS_MAX_AGE} s, sin subdominios) y nosniff en una página servida por S3`, () => request(base + '/web/home-v22-propuesta/index.html', NAV),
      (r) => (r.headers && r.headers['strict-transport-security'] === `max-age=${HSTS_MAX_AGE}` && r.headers['x-content-type-options'] === 'nosniff'
        ? ['OK'] : ['FALLO', r.error || `strict-transport-security=${r.headers['strict-transport-security'] || '(falta)'} · x-content-type-options=${r.headers['x-content-type-options'] || '(falta)'}: ¿falta ${HEADERS_POLICY_NAME} en el comportamiento por defecto?`])],
    [`HSTS en /api/health (respuesta del origen)`, () => request(base + '/api/health', { accept: 'application/json' }),
      (r) => (r.headers && r.headers['strict-transport-security'] === `max-age=${HSTS_MAX_AGE}`
        ? ['OK'] : ['FALLO', r.error || `strict-transport-security=${r.headers['strict-transport-security'] || '(falta)'}`])],
    [rootPublic ? '«/» → 200 (pública mientras ROOT_PUBLIC)' : '«/» sin cookie → 401 con reto Basic', () => request(base + '/', NAV),
      (r) => ((rootPublic ? r.status === 200 : r.status === 401 && r.headers['www-authenticate']) ? ['OK'] : ['FALLO', r.error || `llega ${r.status}`])],
    ['/privacidad.html (enlace antiguo) sin cookie → 301 a /privacidad', () => request(base + '/privacidad.html', NAV),
      (r) => (r.status === 301 && r.headers.location === '/privacidad' ? ['OK'] : ['FALLO', r.error || `llega ${r.status} ${r.headers && r.headers.location ? '→ ' + r.headers.location : ''}`])],
    [`/privacidad sin cookie → 200 HTML${nojs ? ' sin el JS de la app' : ''}`, () => request(base + '/privacidad', NAV), (r) => {
      if (r.status === 403) return ['AVISO', 'S3 da 403: faltan las variantes o el dist (legal --apply / paso 15)'];
      if (r.status !== 200 || !/data-prerendered=/.test(r.body)) return ['FALLO', r.error || `llega ${r.status}`];
      return nojs && /<script\b[^>]*type=["']?module/i.test(r.body) ? ['FALLO', 'la página pública lleva el JS de la app'] : ['OK'];
    }],
  ];
  if (httpUrl !== 'off') {
    checks.push(['http:// /api/health → 403 (el visor solo entra por https)', () => request(httpUrl.replace(/\/+$/, '') + '/api/health'),
      (r) => (r.error ? ['AVISO', `sin respuesta por http (${r.error})`] : r.status === 403 ? ['OK'] : ['FALLO', `llega ${r.status}: ${API_PATH} no está en https-only`])]);
  }
  say(`\nverify ${base}`);
  const tally = { OK: 0, AVISO: 0, FALLO: 0 };
  for (const [label, run, judge] of checks) {
    const [verdict, detail] = judge(await run());
    tally[verdict] += 1;
    say(`${verdict.padEnd(5)} ${label}${detail ? ' · ' + detail : ''}`);
  }
  say(`\n${tally.OK}/${checks.length} OK · ${tally.AVISO} avisos · ${tally.FALLO} fallos`);
  return tally.FALLO ? 1 : 0;
}
