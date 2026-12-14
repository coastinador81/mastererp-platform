import type { ClipQuoteJobState } from '../api/estudioClip';
import type { EstudioCard, EstudioItem, EstudioSceneState } from './estudioCard';

/**
 * Tarjeta «Para crear» del chat (vídeo desde texto, dueño 28-11-2026): Uony la prepara en un turno escrito y llega
 * ya cotizada, con su quoteId. Su «Crear» es el clic del cliente (authorize y confirmations del motor 090) y su
 * estado se lee por la cotización. Aquí, la parte pura: qué tarjeta se cablea, en qué fase está y qué tarjetas
 * aprobadas («Creando», «Resultado») pinta con el título y la escena del propio turno.
 */

/** Fases de la tarjeta del chat.
 *  - `checking`: leyendo su estado al montar («Crear» desactivado).
 *  - `plan`: «Crear» disponible (cotización vigente, o autorizada sin confirmar).
 *  - `expired`: la cotización caducó o se calculó con otra tabla: hay que pedir el precio de nuevo.
 *  - `authorizing`: tras el clic, autorizando y confirmando.
 *  - `creating`: en cola o generándose. `delivering`: generado; falta el fileId de su Drive. `ready`: reproductor.
 *  - `deliveryFailed`: generado y cobrado, entrega pendiente. `noVideo`: Google terminó sin vídeo.
 *  - `failed`: falló antes de llamar a Google, sin coste. `stuck`: confirmado y aun así sin confirmación vigente.
 *  - `error`: no se pudo comprobar el estado o falló el clic. */
export type ChatClipPhase = 'checking' | 'plan' | 'expired' | 'authorizing' | 'creating' | 'delivering' | 'ready'
  | 'deliveryFailed' | 'noVideo' | 'failed' | 'stuck' | 'stalled' | 'error';

// El contrato manda el quoteId como uuid en minúsculas.
const QUOTE_ID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;

/** quoteId de una tarjeta «Para crear» del motor 090 de ESTE hilo, o null si no se cablea. `clipThreadId` es el hilo
 *  dedicado del chat (`estudio-clip:<hilo>`). Sin precio no hay cotización (maxEur y quoteId van juntos): esa tarjeta
 *  se pinta tal cual, con «Crear» desactivado y sin llamar a nada. */
export function chatClipQuoteId(card: EstudioCard, clipThreadId: string): string | null {
  if (card.kind !== 'plan' || card.threadId !== clipThreadId) return null;
  if (typeof card.maxEur !== 'string' || typeof card.quoteId !== 'string' || !QUOTE_ID.test(card.quoteId)) return null;
  return card.quoteId;
}

/** Fase que corresponde al estado leído. `confirmed`: en esta sesión ya se confirmó; si aun así la cotización sigue
 *  `unconfirmed`, la confirmación no prendió y volver a ofrecer «Crear» sería un bucle: `stuck`. */
export function chatClipPhase(state: ClipQuoteJobState, confirmed: boolean): ChatClipPhase {
  switch (state) {
    case 'quoted': return 'plan';
    case 'unconfirmed': return confirmed ? 'stuck' : 'plan';
    case 'expired': return 'expired';
    case 'queued': case 'creating': case 'generated_delivery_pending': return 'creating';
    case 'ready': return 'delivering';
    case 'generated_delivery_failed': return 'deliveryFailed';
    case 'google_no_video': return 'noVideo';
    case 'failed': return 'failed';
    // Horas «creándose» (boceto v3, 11-12-2026): no terminó y no se promete aviso; se puede borrar.
    case 'stalled': return 'stalled';
  }
}

/** ¿Sigue el sondeo? Solo mientras el trabajo está en cola, generándose o entregándose al almacén. */
export function chatClipPolls(state: ClipQuoteJobState): state is 'queued' | 'creating' | 'generated_delivery_pending' {
  return state === 'queued' || state === 'creating' || state === 'generated_delivery_pending';
}

/** La escena del turno (su resumen en español) con el estado del trabajo. */
function sceneItem(plan: EstudioCard, state: EstudioSceneState): EstudioItem {
  return { index: 1, title: plan.scenes?.[0]?.title ?? plan.title, state, durationSec: plan.meta?.durationSec };
}

/** Tarjeta aprobada «Creando» con el título, los metadatos y la escena del propio turno. */
export function chatClipCreatingCard(plan: EstudioCard, state: EstudioSceneState): EstudioCard {
  return { kind: 'creating', threadId: plan.threadId, title: plan.title, meta: plan.meta,
    items: [sceneItem(plan, state)], progress: { current: 1, total: 1 } };
}

/** La pieza en el Google Cloud del cliente, tal como la enseña la tarjeta. */
export interface ChatClipCloudMedia { mediaUrl: string; downloadUrl: string; cloudFolderUrl: string; mediaKind: 'video' | 'image' | 'audio' }

/** Tipo de pieza a partir de su mime. */
export function mediaKindOf(mimeType: string): 'video' | 'image' | 'audio' {
  return mimeType.startsWith('image/') ? 'image' : mimeType.startsWith('audio/') ? 'audio' : 'video';
}

/** Tarjeta aprobada de resultado: con la pieza desde su Google Cloud (`cloud`) y/o el reproductor de su Drive
 *  (`previewFileId`, cuando ya la guardó allí). */
export function chatClipResultCard(plan: EstudioCard, previewFileId?: string | null, cloud?: ChatClipCloudMedia | null): EstudioCard {
  return { kind: 'result', threadId: plan.threadId, title: plan.title, version: 1, meta: plan.meta,
    items: [sceneItem(plan, 'lista')], ...(previewFileId ? { previewFileId } : {}), ...(cloud ?? {}) };
}
