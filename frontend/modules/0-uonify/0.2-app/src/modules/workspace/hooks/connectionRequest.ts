import { create } from 'zustand';
import { currentAccountEmail } from '@/modules/auth';

/**
 * El cliente pide gestionar Google desde el compositor («Configurar IA»): la
 * tarjeta de conexión se abre sobre la caja, sin salir de la conversación y sin
 * volver a pasar por el alta. `settled` indica que ya quedó lista y recogida.
 */
interface ConnectionRequest { account: string | null; settled: boolean }
export const useConnectionRequest = create<ConnectionRequest>(() => ({ account: null, settled: false }));

export function openGoogleConnection() {
  useConnectionRequest.setState({ account: currentAccountEmail(), settled: false });
}
export function settleGoogleConnection() { useConnectionRequest.setState({ settled: true }); }
export function closeGoogleConnection() { useConnectionRequest.setState({ account: null, settled: false }); }
/** Mientras se gestiona la conexión, la caja no abre además una pregunta encima. */
export function useConnectionRequestOpen() {
  return useConnectionRequest(state => state.account !== null && !state.settled);
}
if (typeof window !== 'undefined') window.addEventListener('uonify:identity-changed', closeGoogleConnection);
