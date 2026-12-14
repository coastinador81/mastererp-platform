import { api } from '@/shared/api/client';
import { CONSENT_DOCUMENTS, currentConsent, parseConsents } from '../model/legal';
import type { ConsentId } from '../model/types';
import { currentAccountEmail, setSessionConsents } from '../state/session';

/**
 * Vuelve a aceptar las condiciones que han cambiado, sin pasar por el alta. Solo se envían los documentos que
 * el cliente acaba de marcar, cada uno en su versión vigente: nada se acepta en su nombre. Vale lo que el
 * servidor confirma.
 */
export async function acceptUpdatedTerms(ids: readonly ConsentId[]): Promise<void> {
  const account = currentAccountEmail();
  const saved = await api.post<{ consents?: unknown; outdated?: unknown }>('/onboarding/terms',
    { consents: ids.map(id => ({ id, version: CONSENT_DOCUMENTS[id].version })) }, { signal: AbortSignal.timeout(10_000) });
  if (account !== currentAccountEmail()) throw new Error('Tu sesión ha cambiado.');
  const consents = parseConsents(saved.consents);
  const pending = ids.some(id => !currentConsent(consents, id)) || (Array.isArray(saved.outdated) && saved.outdated.length > 0);
  if (pending) throw new Error('No se ha confirmado el guardado. Inténtalo de nuevo.');
  setSessionConsents(consents);
}
