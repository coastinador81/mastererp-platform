import { CONSENT_DOCUMENTS, TERMS_STEP_CONSENTS } from '../model/legal';

/**
 * El paso «Condiciones» del alta solo pasa si la web envía exactamente las versiones que espera el servidor
 * (backend/modules/0-uonify/0.2-app/app/onboarding.py, DOCUMENTS); si no, POST /api/onboarding/terms da 409
 * consent_version. Del 10-11 al 03-12-2026 no coincidieron y ninguna prueba lo vio: las de la web leen
 * CONSENT_DOCUMENTS y las del servidor, DOCUMENTS. Esta lee los dos.
 */
const SERVIDOR = '../../../../backend/modules/0-uonify/0.2-app/app/onboarding.py'; // desde la carpeta de la app

test('las versiones del paso Condiciones son las mismas en la web y en el servidor', async () => {
  // Node sin sus tipos en la app: import dinámico, solo en esta prueba (vitest corre en la carpeta de la app).
  const fs = (await import(/* @vite-ignore */ `node:${'fs'}`)) as { readFileSync(path: string, encoding: 'utf8'): string };
  const path = (await import(/* @vite-ignore */ `node:${'path'}`)) as { resolve(...partes: string[]): string };
  const cwd = (globalThis as unknown as { process: { cwd(): string } }).process.cwd();
  const fuente = fs.readFileSync(path.resolve(cwd, SERVIDOR), 'utf8');
  const bloque = fuente.match(/^DOCUMENTS\s*=\s*\{([^}]*)\}/m);
  expect(bloque, 'onboarding.py no define DOCUMENTS').not.toBeNull();
  const servidor = Object.fromEntries([...bloque![1].matchAll(/'([^']+)'\s*:\s*'([^']+)'/g)].map(([, id, version]) => [id, version]));
  const web = Object.fromEntries(TERMS_STEP_CONSENTS.map(id => [id, CONSENT_DOCUMENTS[id].version]));
  expect(web).toEqual(servidor);
});
