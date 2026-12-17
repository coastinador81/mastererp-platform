import { useMemo } from 'react';
import { PanResponder, type PanResponderCallbacks } from 'react-native';

/** Creating the native responder registers callbacks; it does not invoke them.
 * Keep that boundary separate from event handlers that read gesture refs.
 */
export function usePanResponder(callbacks: PanResponderCallbacks) {
  return useMemo(() => PanResponder.create(callbacks), [callbacks]);
}
