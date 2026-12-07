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
export const ESTUDIO_LIBRARY_PHASES: readonly ChatClipPhase[] = ['creating', 'delivering', 'deliveryFailed', 'ready'];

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

/** Búsqueda de la Biblioteca por nombre, sin distinguir mayúsculas ni tildes. */
export function estudioMatches(card: EstudioCard, query: string): boolean {
  const fold = (text: string) => text.normalize('NFD').replace(/\p{Diacritic}/gu, '').toLowerCase().trim();
  const wanted = fold(query);
  return !wanted || fold(card.title).includes(wanted);
}
