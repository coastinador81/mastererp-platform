// deploy_edge_io.mjs · Salida sin secretos y directorio privado de deploy_edge.mjs. Partido de
// deploy_edge.mjs (D3, 500 líneas) al añadir el retorno de Amazon (/integrations/amazon/*).
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import crypto from 'node:crypto';

// ── salida: ningún valor de SECRETS puede salir, pase lo que pase ────────────
export const SECRETS = new Set();
export function scrub(text) {
  let s = String(text);
  for (const v of SECRETS) if (v) s = s.split(v).join('«secreto»');
  return s;
}
export const say = (message = '') => process.stdout.write(scrub(message) + '\n');
export class Fatal extends Error {}
export class AwsError extends Fatal {
  constructor(code, message) {
    super(message);
    this.code = code;
  }
}
export const fatal = (message) => {
  throw new Fatal(message);
};

// ── directorio privado (0700) que se borra siempre ───────────────────────────
let WORK = null;
export function work() {
  if (!WORK) {
    WORK = fs.mkdtempSync(path.join(os.tmpdir(), 'uonify-edge-'));
    fs.chmodSync(WORK, 0o700);
  }
  return WORK;
}
export function cleanup() {
  if (WORK) fs.rmSync(WORK, { recursive: true, force: true });
  WORK = null;
}
process.on('exit', cleanup);
for (const signal of ['SIGINT', 'SIGTERM', 'SIGHUP']) process.on(signal, () => {
  cleanup();
  process.exit(130);
});
export function writePrivate(name, text) {
  const file = path.join(work(), `${crypto.randomBytes(6).toString('hex')}-${name}`);
  fs.writeFileSync(file, text, { mode: 0o600, flag: 'wx' });
  return file;
}
