/** Lo que Google ha confirmado del proyecto elegido; «unknown» nunca equivale a comprobado. */
export type Check = 'enabled' | 'missing' | 'unknown';
export interface ProjectChecks { billing: Check; vertex: Check; permissions: Check; credits?: 'unverified'; ready: boolean }

export const CHECK_KEYS = ['billing', 'vertex', 'permissions'] as const;
export const CHECK_NAMES: Record<typeof CHECK_KEYS[number], string> = {
  billing: 'Facturación de Google', vertex: 'Vertex AI', permissions: 'Permisos de uso',
};
export const CHECK_LABELS: Record<Check, string> = {
  enabled: 'Comprobado', missing: 'Por configurar', unknown: 'No se ha podido comprobar',
};
export const CONNECTION_READY = 'Listo: conexión con Google actualizada. Ya puedes seguir.';

const PLAIN: Record<typeof CHECK_KEYS[number], string> = {
  billing: 'la facturación de Google', vertex: 'Vertex AI', permissions: 'los permisos de uso',
};
const list = (items: string[]) => items.length < 2 ? items.join('') : `${items.slice(0, -1).join(', ')} y ${items[items.length - 1]}`;

/** Resultado de comprobar el proyecto: listo, o qué falta dicho en llano. */
export function projectOutcome(checks: ProjectChecks | null | undefined): { ready: boolean; message: string } {
  if (!checks) return { ready: false, message: 'Google está conectado, pero no he podido comprobar tu proyecto. Vuelve a comprobarlo en un momento.' };
  const missing = CHECK_KEYS.filter(key => checks[key] === 'missing').map(key => PLAIN[key]);
  const unknown = CHECK_KEYS.filter(key => checks[key] === 'unknown').map(key => PLAIN[key]);
  if (checks.ready && !missing.length && !unknown.length) return { ready: true, message: CONNECTION_READY };
  const parts = ['Google está conectado, pero tu proyecto aún no está listo.'];
  if (missing.length) parts.push(`Falta configurar ${list(missing)}.`);
  if (unknown.length) parts.push(`No he podido comprobar ${list(unknown)}.`);
  parts.push(missing.length ? 'Complétalo en Google y vuelve a comprobar.' : 'Vuelve a comprobar en un momento.');
  return { ready: false, message: parts.join(' ') };
}

/** Google ha retirado o caducado el permiso: hay que volver a autorizar, no reintentar. */
export function authorizationExpired(error: unknown): boolean {
  const data = (error as { data?: unknown } | null)?.data as { error?: unknown } | null | undefined;
  return !!data && typeof data === 'object' && data.error === 'reauthorize';
}
