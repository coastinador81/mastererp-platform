import { useState, useSyncExternalStore } from 'react';
import { useSession } from '@/modules/auth';
import { queryClient } from '@/shared/api/queryClient';

/** Lo que guardan las tarjetas de conexión de Google al consultar su estado (ConversationConnection). */
interface Snapshot { connection?: { status?: string; checks?: { ready?: boolean } | null } | null }
type Known = 'ready' | 'disconnected' | 'other';

function known(account: string | undefined): Known {
  const connection = account ? queryClient.getQueryData<Snapshot>(['google-cloud', account])?.connection : undefined;
  if (connection?.status === 'connected' && connection.checks?.ready) return 'ready';
  return connection?.status === 'disconnected' ? 'disconnected' : 'other';
}
const subscribe = (notify: () => void) => queryClient.getQueryCache().subscribe(event => {
  if (event.query.queryKey[0] === 'google-cloud') notify();
});

export interface GoogleCloudReturn {
  /** Veces que la conexión ha pasado a estar lista mientras se mira: lo que no se pudo ver por eso se pide otra vez. */
  returns: number;
  /** Consta que hoy no hay conexión (ni caducada): se pide «conectar», no «volver a conectar». */
  disconnected: boolean;
}

/**
 * Lo que las tarjetas de conexión ya han averiguado de Google Cloud. Solo escucha lo que ellas guardan: no hace
 * ninguna petición propia ni cambia cuándo preguntan ellas. Sin tarjeta abierta no sabe nada y no cuenta nada.
 */
export function useGoogleCloudReturn(): GoogleCloudReturn {
  const account = useSession().user?.email;
  const state = useSyncExternalStore(subscribe, () => known(account));
  const [seen, setSeen] = useState({ account, state, returns: 0 });
  let returns = seen.returns;
  if (seen.account !== account || seen.state !== state) {
    // Solo cuenta el paso a «lista» dentro de la misma cuenta; al cambiar de cuenta no vuelve nada.
    if (seen.account === account && state === 'ready') returns += 1;
    setSeen({ account, state, returns });
  }
  return { returns, disconnected: state === 'disconnected' };
}
