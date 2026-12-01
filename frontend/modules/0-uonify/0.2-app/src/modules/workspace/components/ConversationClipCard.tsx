import type { EstudioClipClient } from '../api/estudioClip';
import { focusComposer } from '../hooks/actions';
import { CHAT_CLIP_NOT_CHARGED, CHAT_CLIP_UNKNOWN, useChatClip } from '../hooks/chatClip';
import type { EstudioCard } from '../model/estudioCard';
import { ConversationEstudioCard } from './ConversationEstudioCard';
import { EstudioClipNotice } from './EstudioClipNotice';
import { EstudioDeliveryCard } from './EstudioDeliveryCard';
import '../styles/conversation-estudio-cards.css';

// Textos de los estados de esta tarjeta, pendientes del visto bueno del dueño. Los rótulos «No creada · sin coste» y
// «Sin confirmar · sin coste» son los aprobados del Estudio (29-10-2026). Nunca «se creó» de un vídeo que no existe.
export const CHAT_CLIP_EXPIRED = 'Este precio ha caducado. Pídeme el precio de nuevo para poder crearlo.';
export const CHAT_CLIP_NO_VIDEO = 'Google terminó sin crear el vídeo; a veces lo frena su filtro de contenido. No hay nada que ver ni que guardar en tu Drive, y Google puede cobrarlo en tu proyecto. Si quieres, cuéntame otra versión.';
export const CHAT_CLIP_FAILED = 'No se pudo crear esta vez y no se te ha cobrado nada. Si quieres, pídemelo de nuevo.';
export const CHAT_CLIP_STUCK = 'No he podido ponerlo en marcha y no se te ha cobrado nada. Si quieres, pídemelo de nuevo.';

/**
 * La tarjeta «Para crear» que llega con el turno escrito de Uony (vídeo desde texto, sin foto), cableada al motor 090:
 * «Crear» es el clic del cliente (authorize y confirmations); después sigue el estado, lo lleva a su Drive y reproduce
 * el vídeo dentro de la tarjeta. Al recargar recupera su estado por la cotización. Pinta siempre las tarjetas
 * aprobadas («Para crear», «Creando», resultado y la entrega honesta) con el título y la escena del propio turno.
 * Las acciones de la tarjeta («Crear», «Cambiar») solo salen en el último mensaje, como en el resto del Estudio. Si el
 * cliente escribe algo después (p. ej., «Sí, créalo»), se queda sin «Crear»: qué hacer entonces lo decide el dueño
 * (README de 0.2-app, «Pendientes»).
 */
export function ConversationClipCard({ card, quoteId, active, client }: { card: EstudioCard; quoteId: string; active: boolean; client?: EstudioClipClient }) {
  const { phase, card: progress, message, hasJob, create, recheck } = useChatClip({ plan: card, quoteId, client });

  if (phase === 'checking' || phase === 'plan' || phase === 'authorizing') {
    return <ConversationEstudioCard card={card} active={active} handlers={{ onCreate: create }} planState={{ busy: phase !== 'plan' }} />;
  }
  if (phase === 'expired') return <ConversationEstudioCard card={card} active={active} planState={{ note: CHAT_CLIP_EXPIRED }} />;
  if (progress) return <ConversationEstudioCard card={progress} active={active} />;
  if (phase === 'delivering') {
    return <EstudioDeliveryCard eyebrow={message ? 'Guardado pendiente' : 'Guardándose en tu Drive'} text={message ?? undefined} onRecheck={recheck} />;
  }
  if (phase === 'deliveryFailed') return <EstudioDeliveryCard eyebrow="Guardado pendiente" onRecheck={recheck} />;

  const change = active ? <button type="button" className="estudio-secondary" onClick={focusComposer}>Cambiar</button> : null;
  if (phase === 'noVideo') return <EstudioClipNotice eyebrow="Sin vídeo" title={card.title} text={CHAT_CLIP_NO_VIDEO}>{change}</EstudioClipNotice>;
  if (phase === 'failed') return <EstudioClipNotice eyebrow="No creada · sin coste" title={card.title} text={CHAT_CLIP_FAILED}>{change}</EstudioClipNotice>;
  if (phase === 'stuck') return <EstudioClipNotice eyebrow="Sin confirmar · sin coste" title={card.title} text={CHAT_CLIP_STUCK}>{change}</EstudioClipNotice>;

  // `error` (o una fase sin su tarjeta): no se pudo comprobar o falló el clic. Volver a comprobar no crea ni cobra; si
  // no hay nada en marcha, vuelve la tarjeta «Para crear» con su precio, y solo su «Crear» autoriza. «Sin coste» solo
  // cuando la lectura lo confirmó (CHAT_CLIP_NOT_CHARGED); si no se sabe, no se promete.
  const text = message ?? CHAT_CLIP_UNKNOWN;
  const notCharged = text === CHAT_CLIP_NOT_CHARGED;
  return (
    <EstudioClipNotice eyebrow={hasJob && !notCharged ? 'Creando' : 'Para crear'} text={text} alert>
      <button type="button" className="estudio-primary" onClick={recheck}>{notCharged ? 'Reintentar' : 'Comprobar de nuevo'}</button>
    </EstudioClipNotice>
  );
}
