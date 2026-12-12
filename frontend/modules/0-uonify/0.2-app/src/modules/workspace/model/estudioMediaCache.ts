import { useState } from 'react';

/**
 * Piezas del Estudio ya bajadas al navegador (12-12-2026, el dueño: «paso de vídeo a vídeo y tarda en cargar; en
 * Higgsfield está allí al 100 %»). Medido en ai-dev: cada vídeo nuevo tardaba ~3 s en enseñar su primer fotograma,
 * porque el reproductor hacía tres peticiones seguidas a /media (inicio, salto al final a por el índice «moov» y
 * vuelta), cada una de ~1 s pasando por nuestro servidor hasta el Google Cloud del cliente. Los ya vistos salían en
 * 27 ms. Aquí, en cuanto la Biblioteca sabe qué piezas están listas, se bajan enteras en segundo plano (de dos en
 * dos, la elegida primero) y se guardan como blob: al pasar de una a otra el reproductor ya las tiene en memoria.
 *
 * Límite de memoria: si se pasa de MAX_BYTES se sueltan las más antiguas (nunca la que se está viendo, que ya tiene su
 * blob en el reproductor). Si una bajada falla, no pasa nada: el reproductor sigue usando la URL normal.
 */
const MAX_BYTES = 200 * 1024 * 1024;
const PARALLEL = 2;

interface Entry { url: string; bytes: number }
const ready = new Map<string, Entry>();
const pending = new Set<string>();
let queue: string[] = [];
let active = 0;
let total = 0;

function evict(keep: string): void {
  for (const [src, entry] of ready) {
    if (total <= MAX_BYTES) return;
    if (src === keep) continue;
    URL.revokeObjectURL(entry.url);
    ready.delete(src);
    total -= entry.bytes;
  }
}

function pump(): void {
  while (active < PARALLEL && queue.length) {
    const src = queue.shift() as string;
    if (ready.has(src) || pending.has(src)) continue;
    pending.add(src);
    active += 1;
    fetch(src, { credentials: 'same-origin' })
      .then(res => (res.ok ? res.blob() : null))
      .then(blob => {
        if (!blob || !blob.size) return;
        ready.set(src, { url: URL.createObjectURL(blob), bytes: blob.size });
        total += blob.size;
        evict(src);
      })
      .catch(() => undefined)
      .finally(() => { pending.delete(src); active -= 1; pump(); });
  }
}

/** Pone a bajar estas piezas, en este orden (la primera, la elegida). Las que ya están o se bajan no se repiten. */
export function prefetchEstudioMedia(srcs: Array<string | undefined>): void {
  if (typeof fetch !== 'function' || typeof URL.createObjectURL !== 'function') return;
  const wanted = srcs.filter((src): src is string => !!src && !ready.has(src) && !pending.has(src));
  if (!wanted.length) return;
  queue = [...new Set([...wanted, ...queue.filter(src => !wanted.includes(src))])];
  pump();
}

/** La copia en memoria de la pieza, si ya está bajada. */
export function cachedEstudioMedia(src: string | undefined): string | undefined {
  return src ? ready.get(src)?.url : undefined;
}

/**
 * La URL que debe usar el reproductor: la copia en memoria si ya está; si no, la normal. Se fija para cada pieza: si la
 * copia llega con el vídeo ya en marcha no se cambia (cortaría la reproducción); la próxima vez ya sale al instante.
 */
export function useEstudioMediaSrc(src: string | undefined): string | undefined {
  const [held, setHeld] = useState(() => ({ src, use: cachedEstudioMedia(src) ?? src }));
  if (held.src !== src) {
    const next = { src, use: cachedEstudioMedia(src) ?? src };
    setHeld(next);
    return next.use;
  }
  return held.use;
}

/** Solo para las pruebas: vacía la memoria. */
export function resetEstudioMediaCache(): void {
  for (const entry of ready.values()) URL.revokeObjectURL(entry.url);
  ready.clear();
  pending.clear();
  queue = [];
  active = 0;
  total = 0;
}
