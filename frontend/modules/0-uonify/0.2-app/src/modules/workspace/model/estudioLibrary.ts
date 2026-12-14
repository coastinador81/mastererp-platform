import { estudioClipThreadId } from '../api/estudioClip';
import { chatClipQuoteId, type ChatClipPhase } from './chatClip';
import { estudioCardOf, type EstudioCard } from './estudioCard';
import type { Thread } from './workspaceState';

/**
 * Biblioteca de la pantalla del Estudio (paso 1 del boceto v3, orden del dueño del 04-12-2026): los vídeos que el
 * cliente ha pedido a Uony en sus conversaciones. Cada vídeo nace de una tarjeta «Para crear» con su cotización; su
 * estado (creándose, guardándose en su Drive o listo) se lee después por esa cotización, igual que en la tarjeta del
 * chat. Aquí solo se reúnen las tarjetas, de la más reciente a la más antigua: no se lee, ni se crea, ni se cobra nada.
 */
export interface EstudioLibraryEntry {
  /** Clave estable: la cotización de la tarjeta. */
  key: string;
  /** Hilo del chat del que sale el vídeo. */
  chatThreadId: string;
  /** La tarjeta «Para crear» del turno (card-safe): título, escena y metadatos. */
  plan: EstudioCard;
  quoteId: string;
}

/** Tope de tarjetas que la pantalla comprueba a la vez; las más antiguas quedan fuera. */
export const ESTUDIO_LIBRARY_LIMIT = 40;

/** Fases en las que el vídeo existe y se enseña en la Biblioteca (el resto no tiene vídeo que ver). */
export const ESTUDIO_LIBRARY_PHASES: readonly ChatClipPhase[] = ['creating', 'delivering', 'deliveryFailed', 'stalled', 'ready'];

export function inEstudioLibrary(phase: ChatClipPhase | undefined): boolean {
  return !!phase && ESTUDIO_LIBRARY_PHASES.includes(phase);
}

/** Las tarjetas «Para crear» con cotización de todas las conversaciones, de la más reciente a la más antigua. */
export function estudioLibraryEntries(threads: readonly Thread[], limit = ESTUDIO_LIBRARY_LIMIT): EstudioLibraryEntry[] {
  const entries: EstudioLibraryEntry[] = [];
  const seen = new Set<string>();
  for (const thread of threads) {
    const clipThread = estudioClipThreadId(thread.id);
    for (const message of thread.messages) {
      const card = estudioCardOf(message.estudioCard, message.role);
      const quoteId = card ? chatClipQuoteId(card, clipThread) : null;
      if (!card || !quoteId || seen.has(quoteId)) continue;
      seen.add(quoteId);
      entries.push({ key: quoteId, chatThreadId: thread.id, plan: card, quoteId });
    }
  }
  return entries.reverse().slice(0, limit);
}

/** Duración y formato del vídeo para la Biblioteca y la cabecera («8 s · 16:9»). */
export function estudioVideoDetail(card: EstudioCard, withResolution = false): string {
  const meta = card.meta;
  return [meta?.durationSec ? `${meta.durationSec} s` : null, meta?.aspect, withResolution ? meta?.resolution : null]
    .filter(Boolean).join(' · ');
}

/** Tipo de pieza, por la tarjeta «Para crear» que la pidió (o por lo que ya sirvió su Google Cloud). */
export type EstudioPieceKind = 'video' | 'image' | 'voice' | 'music';

export function estudioPieceKind(card: EstudioCard, served?: EstudioCard | null): EstudioPieceKind {
  // 14-12: el formato de la tarjeta manda (imagen, voz y música lo traen desde el plan); antes una imagen creándose
  // salía como «Vídeo» en la Biblioteca hasta terminar, porque el título del ítem es la escena, no «Imagen».
  const format = (card.meta ?? card.imageMeta)?.format?.toLowerCase() ?? '';
  const item = card.items?.[0]?.title?.toLowerCase() ?? '';
  if (served?.mediaKind === 'image' || format === 'imagen' || item === 'imagen') return 'image';
  if (format === 'música' || item.startsWith('música') || item.startsWith('musica')) return 'music';
  if (served?.mediaKind === 'audio' || format === 'voz en off' || item.startsWith('voz')) return 'voice';
  return 'video';
}

/** Filtros de la Biblioteca (boceto v3). */
export type EstudioLibraryFilter = 'all' | 'video' | 'image' | 'audio';
export const ESTUDIO_LIBRARY_FILTERS: readonly { id: EstudioLibraryFilter; label: string }[] = [
  { id: 'all', label: 'Todos' }, { id: 'video', label: 'Vídeos' }, { id: 'image', label: 'Imágenes' }, { id: 'audio', label: 'Voz y música' },
];

export function estudioFilterMatches(kind: EstudioPieceKind, filter: EstudioLibraryFilter): boolean {
  if (filter === 'all') return true;
  if (filter === 'audio') return kind === 'voice' || kind === 'music';
  return kind === filter;
}

/**
 * Búsqueda de la Biblioteca por nombre o producto, sin distinguir mayúsculas ni tildes: el título, la escena y los
 * elementos que la tarjeta cita (personas, productos y lugares).
 */
export function estudioMatches(card: EstudioCard, query: string): boolean {
  const fold = (text: string) => text.normalize('NFD').replace(/\p{Diacritic}/gu, '').toLowerCase().trim();
  const wanted = fold(query).replace(/^@/, '');
  if (!wanted) return true;
  const texts = [card.title, ...(card.scenes ?? []).flatMap(scene => [scene.title, scene.subtitle ?? '',
    ...(scene.tags ?? []).map(tag => tag.label)])];
  return texts.some(text => fold(text).replace(/@/g, '').includes(wanted));
}
