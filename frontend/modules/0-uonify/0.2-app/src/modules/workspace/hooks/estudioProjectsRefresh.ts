import { useEffect, useRef } from 'react';
import { ESTUDIO_PIECE_STARTED } from './chatClip';

/** Tras un cambio, se relee al momento y otra vez un poco después (lo que Uony guarda puede llegar justo detrás). */
export const PROJECTS_REFRESH_MS = [400, 3000] as const;

/**
 * 18-12-2026 (pruebas del dueño): la lista de proyectos de la Biblioteca solo se leía al abrir Estudio, así que lo que
 * Uony creaba o enlazaba desde el chat no salía hasta refrescar. Se vuelve a leer cuando llega un mensaje nuevo al
 * chat, cuando una pieza cambia de estado, cuando arranca una pieza y al volver a la pestaña. Solo lee.
 */
export function useEstudioProjectsRefresh(reload: () => void, messages: number, phases: string): void {
  const seen = useRef<string | null>(null);
  useEffect(() => {
    const signature = `${messages}|${phases}`;
    if (seen.current === null || seen.current === signature) { seen.current = signature; return undefined; }
    seen.current = signature;
    const timers = PROJECTS_REFRESH_MS.map(ms => setTimeout(reload, ms));
    return () => timers.forEach(clearTimeout);
  }, [messages, phases, reload]);
  useEffect(() => {
    if (typeof window === 'undefined') return undefined;
    const onVisible = () => { if (document.visibilityState === 'visible') reload(); };
    window.addEventListener(ESTUDIO_PIECE_STARTED, reload);
    document.addEventListener('visibilitychange', onVisible);
    return () => {
      window.removeEventListener(ESTUDIO_PIECE_STARTED, reload);
      document.removeEventListener('visibilitychange', onVisible);
    };
  }, [reload]);
}
