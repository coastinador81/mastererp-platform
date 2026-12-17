/**
 * Aprobar por chat (decisión del dueño, 17-12-2026): «si Uony me presenta el presupuesto y yo se lo apruebo en el chat,
 * eso ya es aprobado y no tengo que dar clic a la tarjeta de crear».
 *
 * La respuesta del turno trae `estudioApproval.quoteIds`: las tarjetas «Para crear» cuyo precio el cliente acaba de
 * aceptar por escrito. Aquí se anotan y se avisa a las tarjetas; cada tarjeta (useChatClip) hace entonces lo mismo que
 * su clic en «Crear» (authorize + confirmación con la sesión del cliente). Cada cotización se usa una sola vez, también
 * entre recargas, para que una respuesta vieja no ponga nada en marcha de nuevo.
 */
export const ESTUDIO_APPROVED = 'uonify:estudio-approved';
const USED_KEY = 'uonify:estudio-approved-used';
const QUOTE_ID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;

const pending = new Set<string>();

function used(): string[] {
  try {
    const value: unknown = JSON.parse(window.localStorage.getItem(USED_KEY) ?? '[]');
    return Array.isArray(value) ? value.filter((item): item is string => typeof item === 'string') : [];
  } catch { return []; }
}

function markUsed(quoteId: string): void {
  try { window.localStorage.setItem(USED_KEY, JSON.stringify([...used().filter(id => id !== quoteId), quoteId].slice(-50))); }
  catch { /* sin almacenamiento: vale con la memoria de esta pestaña */ }
}

/** Las cotizaciones aprobadas de una respuesta (`estudioApproval`), validadas. */
export function approvedQuoteIdsOf(value: unknown): string[] {
  if (typeof value !== 'object' || value === null) return [];
  const ids = (value as { quoteIds?: unknown }).quoteIds;
  return Array.isArray(ids) ? ids.filter((id): id is string => typeof id === 'string' && QUOTE_ID.test(id)).slice(0, 12) : [];
}

/** Anota las cotizaciones que el cliente aprobó en el chat y avisa a sus tarjetas. */
export function approveEstudioPieces(quoteIds: string[]): void {
  if (typeof window === 'undefined' || !quoteIds.length) return;
  const done = new Set(used());
  const fresh = quoteIds.filter(id => !done.has(id));
  fresh.forEach(id => pending.add(id));
  if (fresh.length) window.dispatchEvent(new CustomEvent<string[]>(ESTUDIO_APPROVED, { detail: fresh }));
}

/** true una sola vez si esta cotización está aprobada por chat y aún no se usó (la tarjeta la crea entonces). */
export function takeEstudioApproval(quoteId: string): boolean {
  if (!pending.has(quoteId)) return false;
  pending.delete(quoteId);
  markUsed(quoteId);
  return true;
}
