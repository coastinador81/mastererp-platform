import { CONSENT_DOCUMENTS, TERMS_STEP_CONSENTS, missingConsents } from './legal';
import type { ConsentId, ConsentRecord } from './types';

/**
 * Condiciones que cambian con la sesión abierta: se vuelven a aceptar donde está el cliente, sin pasar por el
 * alta. Los textos son de Legal (07-12-2026). Una casilla por documento cambiado, nunca marcada de antemano.
 */
export const UPDATED_TERMS_ACCEPT = 'Aceptar y continuar';
/** La web no puede enseñar fielmente qué ha cambiado (su copia de las condiciones es anterior): al recargar se piden en el alta. */
export const UPDATED_TERMS_RELOAD = 'Las condiciones han cambiado. Recarga la página para revisarlas.';

const HEADINGS: Partial<Record<ConsentId, string>> = {
  terms: 'Hemos actualizado las Condiciones del servicio. Para seguir preparando tu proyecto, revísalas y acéptalas.',
  privacy: 'Hemos actualizado la Política de privacidad. Para seguir preparando tu proyecto, revísala y acéptala.',
  'ai-third-party': 'Hemos actualizado las condiciones de los modelos de IA de terceros. Para seguir preparando tu proyecto, revísalas y acéptalas.',
};
const SEVERAL = 'Hemos actualizado algunas condiciones. Para seguir preparando tu proyecto, revísalas y acéptalas.';

/** Frase que explica qué se pide: nombra el documento cuando es uno solo. */
export const updatedTermsHeading = (ids: readonly ConsentId[]): string => (ids.length === 1 && HEADINGS[ids[0]]) || SEVERAL;

/**
 * Qué cambió en una versión, en una línea. No sustituye al documento enlazado. Cada línea vale solo para su
 * versión: si el documento vuelve a cambiar y Legal no ha escrito otra, se enseña solo el enlace.
 */
const CHANGES: Partial<Record<ConsentId, { version: string; text: string }>> = {
  terms: { version: '2026-12-04', text: 'Ahora, para crear algo que gasta, solo cuenta tu clic en «Crear»: escribir «sí» ya no crea ni gasta.' },
  privacy: { version: '2026-11-09', text: 'Es una actualización de versión; no cambia qué datos recogemos ni cómo los tratamos.' },
};
export function termsChange(id: ConsentId): string | null {
  const change = CHANGES[id];
  return change?.version === CONSENT_DOCUMENTS[id].version ? change.text : null;
}

/**
 * Qué pedir al cliente:
 * - una lista de documentos, en el orden del alta: los que el servidor da por caducados en su rechazo y, si
 *   no los dice, los que la cuenta no tiene aceptados en su versión vigente;
 * - «reload»: la web no conoce la versión que hay que aceptar, o no sabe qué ha cambiado;
 * - «profile»: el servidor dice que no hay documentos caducados; lo que falta es otra cosa del alta.
 */
export type UpdatedTermsRequest = ConsentId[] | 'reload' | 'profile';
export function updatedTerms(refusal: unknown, consents: readonly ConsentRecord[]): UpdatedTermsRequest {
  const outdated = ((refusal as { data?: unknown } | null)?.data as { outdated?: unknown } | null | undefined)?.outdated;
  if (Array.isArray(outdated)) {
    if (outdated.length === 0) return 'profile';
    const named = outdated.map(item => (item && typeof item === 'object' ? item as { id?: unknown; version?: unknown } : {}));
    const ids = TERMS_STEP_CONSENTS.filter(id => named.some(item => item.id === id));
    // Un documento que la web no conoce, o en una versión que no es la de su copia, no se enseña a medias.
    if (ids.length !== named.length || named.some(item => item.version !== CONSENT_DOCUMENTS[item.id as ConsentId].version)) return 'reload';
    return ids;
  }
  const missing = missingConsents(consents);
  return missing.length > 0 ? missing : 'reload';
}
