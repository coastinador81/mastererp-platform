import { focusComposer } from '../hooks/actions';
import { closeGoogleConnection, settleGoogleConnection, useConnectionRequest } from '../hooks/connectionRequest';
import { useSession } from './authBridge';
import { ConversationConnection } from './ConversationConnection';

/**
 * Conexión de Google pedida desde «Configurar IA»: la tarjeta de siempre, ya
 * desplegada sobre el compositor. El alta no se vuelve a abrir en la conversación.
 */
const dismiss = () => { closeGoogleConnection(); focusComposer(); };

export function ConversationConnectionRequest() {
  const requested = useConnectionRequest(state => state.account);
  const opens = useConnectionRequest(state => state.opens);
  const { user, status } = useSession();
  if (status !== 'ready' || !user || requested !== user.email) return null;
  return <div className="conversation-connection-request">
    <ConversationConnection provider="cloud" account={user.email} initiallyExpanded expandRequest={opens} onSettled={settleGoogleConnection} onDismiss={dismiss} />
  </div>;
}
