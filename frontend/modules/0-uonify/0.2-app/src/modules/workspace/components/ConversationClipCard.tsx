import { useEffect } from 'react';
import type { EstudioClipClient } from '../api/estudioClip';
import { focusComposer } from '../hooks/actions';
import { openGoogleConnection } from '../hooks/connectionRequest';
import { CHAT_CLIP_NOT_CHARGED, CHAT_CLIP_UNKNOWN, useChatClip } from '../hooks/chatClip';
import type { ChatClipPhase } from '../model/chatClip';
import type { EstudioCard } from '../model/estudioCard';
import { ConversationEstudioCard, type EstudioResultState } from './ConversationEstudioCard';
import { EstudioClipNotice } from './EstudioClipNotice';
import { DELIVERY_FAILED_LABEL, DELIVERY_FAILED_TEXT, EstudioDeliveryCard } from './EstudioDeliveryCard';
import '../styles/conversation-estudio-cards.css';

// Textos de los estados de esta tarjeta, pendientes del visto bueno del dueño. Los rótulos «No creada · sin coste» y
// «Sin confirmar · sin coste» son los aprobados del Estudio (29-10-2026). Nunca «se creó» de un vídeo que no existe.
export const CHAT_CLIP_EXPIRED = 'Este precio ha caducado. Pídeme el precio de nuevo para poder crearlo.';
export const CHAT_CLIP_NO_VIDEO = 'Google terminó sin crear el vídeo; a veces lo frena su filtro de contenido. No hay nada que ver ni que guardar en tu Drive, y Google puede cobrarlo en tu proyecto. Si quieres, cuéntame otra versión.';
export const CHAT_CLIP_FAILED = 'No se pudo crear esta vez y no se te ha cobrado nada. Si quieres, pídemelo de nuevo.';
// Pieza atascada (11-12-2026): no se afirma si hubo coste, porque no se sabe.
export const CHAT_CLIP_STALLED = 'Esta pieza no terminó y ya no terminará. Puedes borrarla y pedírmela de nuevo.';
export const CHAT_CLIP_STUCK = 'No he podido ponerlo en marcha y no se te ha cobrado nada. Si quieres, pídemelo de nuevo.';
// Texto exacto del dueño (02-12-2026) para la tarjeta del vídeo terminado.
export const CHAT_CLIP_DRIVE_NOTE = 'Drive puede tardar unos minutos en dejar el vídeo listo para verse.';

// Tarjeta del vídeo terminado (dueño, 02-12-2026): sin «Publicar», porque hoy ese botón no haría nada, y con la línea
// que avisa de que Drive puede tardar en dejarlo listo para verse.
const RESULT: EstudioResultState = {
  publish: false,
  note: CHAT_CLIP_DRIVE_NOTE,
};

/**
 * La tarjeta «Para crear» que llega con el turno escrito de Uony (vídeo desde texto, sin foto), cableada al motor 090:
 * «Crear» es el clic del cliente (authorize y confirmations); después sigue el estado, lo lleva a su Drive y reproduce
 * el vídeo dentro de la tarjeta. Al recargar recupera su estado por la cotización. Pinta siempre las tarjetas
 * aprobadas («Para crear», «Creando», resultado y la entrega honesta) con el título y la escena del propio turno.
 * `active`: es la tarjeta de vídeo más reciente del hilo (la última «Para crear», tenga precio o no). Solo ella tiene
 * «Crear», aunque el cliente escriba después, mientras su precio valga (decisión del dueño del 02-12-2026, opción (a)
 * de H1). Desde el 17-12-2026 (dueño) un «sí» escrito al precio también vale: la respuesta de Uony trae la aprobación y
 * la tarjeta hace sola lo mismo que «Crear» (useChatClip, model/estudioApproval). Si ese
 * clic falla sin coste, su «Reintentar» sigue la misma regla. Las tarjetas de vídeo anteriores conservan su precio, sin
 * «Crear» ni «Reintentar». `last`: está en el último mensaje del hilo. El resto de acciones (las del vídeo terminado,
 * el «Cambiar» de los avisos y «Comprobar de nuevo» como botón sólido) sigue la regla del resto de tarjetas del
 * Estudio: solo en el último mensaje (un solo botón sólido por vista).
 */
/** Versión dentro de «Crear las N» (ConversationClipVersions): su «Crear» lo da el grupo, que sube `createTick`. */
export interface ClipCardGroup { createTick: number; onPhase: (quoteId: string, phase: ChatClipPhase) => void }

export function ConversationClipCard({ card, quoteId, active, last, client, group }: { card: EstudioCard; quoteId: string; active: boolean; last: boolean; client?: EstudioClipClient; group?: ClipCardGroup }) {
  const { phase, card: progress, message, needsGoogle, hasJob, create, recheck, saveToDrive, drive } = useChatClip({ plan: card, quoteId, client });
  const onPhase = group?.onPhase;
  const createTick = group?.createTick ?? 0;
  useEffect(() => { onPhase?.(quoteId, phase); }, [onPhase, quoteId, phase]);
  // «Crear las N»: cada versión que sigue «Para crear» se autoriza con ese mismo clic del cliente.
  useEffect(() => {
    if (createTick > 0 && phase === 'plan') create();
    // eslint-disable-next-line react-hooks/exhaustive-deps -- solo al pulsar «Crear las N».
  }, [createTick]);
  // Fuera de «Crear», como el resto de tarjetas del Estudio: acciones solo en el último mensaje.
  const live = active && last;

  if (phase === 'checking' || phase === 'plan' || phase === 'authorizing') {
    // En un grupo de versiones, «Crear» y «Cambiar» están una sola vez, debajo de todas.
    if (group) return <ConversationEstudioCard card={card} active={false} />;
    return <ConversationEstudioCard card={card} active={active} handlers={{ onCreate: create }} planState={{ busy: phase !== 'plan' }} />;
  }
  // Caducada: la nota pide el precio de nuevo y no queda «Crear» (ConversationEstudioCard, `planState.note`).
  if (phase === 'expired') return <ConversationEstudioCard card={card} active={active} planState={{ note: CHAT_CLIP_EXPIRED }} />;
  if (progress) return <ConversationEstudioCard card={progress} active={live} resultState={{ ...RESULT, onSaveDrive: saveToDrive, driveSaving: drive.saving, driveMessage: drive.message }} />;
  if (phase === 'delivering') {
    return <EstudioDeliveryCard eyebrow={message ? 'Guardado pendiente' : 'Guardándose en tu Google Cloud'} text={message ?? undefined} onRecheck={recheck} onReconnect={needsGoogle ? openGoogleConnection : undefined} secondary={!live} />;
  }
  if (phase === 'deliveryFailed') return <EstudioDeliveryCard eyebrow={DELIVERY_FAILED_LABEL} text={DELIVERY_FAILED_TEXT} onRecheck={recheck} secondary={!live} />;

  const change = live ? <button type="button" className="estudio-secondary" onClick={focusComposer}>Cambiar</button> : null;
  if (phase === 'noVideo') return <EstudioClipNotice eyebrow="Sin vídeo" title={card.title} text={CHAT_CLIP_NO_VIDEO}>{change}</EstudioClipNotice>;
  if (phase === 'failed') return <EstudioClipNotice eyebrow="No creada · sin coste" title={card.title} text={CHAT_CLIP_FAILED}>{change}</EstudioClipNotice>;
  if (phase === 'stalled') return <EstudioClipNotice eyebrow="No terminó" title={card.title} text={CHAT_CLIP_STALLED}>{change}</EstudioClipNotice>;
  if (phase === 'stuck') return <EstudioClipNotice eyebrow="Sin confirmar · sin coste" title={card.title} text={CHAT_CLIP_STUCK}>{change}</EstudioClipNotice>;

  // `error` (o una fase sin su tarjeta): no se pudo comprobar o falló el clic. Volver a comprobar no crea ni cobra; si
  // no hay nada en marcha, vuelve la tarjeta «Para crear» con su precio, y solo su «Crear» autoriza. «Sin coste» solo
  // cuando la lectura lo confirmó (CHAT_CLIP_NOT_CHARGED); si no se sabe, no se promete.
  const text = message ?? CHAT_CLIP_UNKNOWN;
  const notCharged = text === CHAT_CLIP_NOT_CHARGED;
  // «Crear» falló sin coste: «Reintentar» vuelve a su «Crear» y sigue su regla. En una tarjeta de vídeo anterior ya no
  // se puede crear: conserva su precio, sin acciones, en vez de invitar a un reintento que no puede hacerse.
  if (notCharged && !active) return <ConversationEstudioCard card={card} active={false} />;
  return (
    <EstudioClipNotice eyebrow={hasJob && !notCharged ? 'Creando' : 'Para crear'} text={text} alert>
      <button type="button" className={notCharged || live ? 'estudio-primary' : 'estudio-secondary'} onClick={recheck}>{notCharged ? 'Reintentar' : 'Comprobar de nuevo'}</button>
    </EstudioClipNotice>
  );
}
