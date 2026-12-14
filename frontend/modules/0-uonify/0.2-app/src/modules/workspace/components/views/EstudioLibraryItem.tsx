import { useEffect } from 'react';
import clsx from 'clsx';
import { Mic, Music } from 'lucide-react';
import { Icon } from '@/shared/ui';
import type { EstudioClipClient } from '../../api/estudioClip';
import { useChatClip } from '../../hooks/chatClip';
import type { ChatClipPhase } from '../../model/chatClip';
import type { EstudioCard } from '../../model/estudioCard';
import { estudioPieceKind, estudioVideoDetail, inEstudioLibrary, type EstudioLibraryEntry } from '../../model/estudioLibrary';

/** Lo que la pantalla sabe de un vídeo: su fase, su tarjeta (creándose o lista) y cómo volver a comprobarlo. */
export interface EstudioClipView {
  phase: ChatClipPhase;
  card: EstudioCard | null;
  message: string | null;
  recheck: () => void;
  /** 14-12: el permiso de Google caducó y hay que volver a conectarlo. */
  needsGoogle?: boolean;
  /** «Guardar en Drive» (11-12-2026): opcional, la pieza ya está en su Google Cloud. */
  saveToDrive?: () => void;
  drive?: { saving: boolean; message: string | null };
}

/** Rótulo del estado mientras el vídeo no está listo para verse (los de las tarjetas del chat). */
export function estudioPhaseLabel(phase: ChatClipPhase): string | null {
  if (phase === 'creating') return 'Creándose';
  if (phase === 'delivering') return 'Guardándose en tu Google Cloud';
  if (phase === 'deliveryFailed') return 'No se pudo guardar';
  if (phase === 'stalled') return 'No terminó';
  return null;
}

/**
 * Un vídeo de la Biblioteca. Lee su estado por la cotización con el mismo hook que la tarjeta del chat (useChatClip):
 * al montar solo lee; aquí nunca se llama a `create`, así que no se crea ni se cobra nada. Si la tarjeta no llegó a
 * crear un vídeo (sin pulsar «Crear», caducada o fallida), no se pinta.
 */
export function EstudioLibraryItem({ entry, client, selected, hidden = false, onSelect, onState }: {
  entry: EstudioLibraryEntry;
  client?: EstudioClipClient;
  selected: boolean;
  /** Fuera de la búsqueda: sigue comprobando su estado, pero no se pinta. */
  hidden?: boolean;
  onSelect: (key: string) => void;
  onState: (key: string, view: EstudioClipView) => void;
}) {
  const { phase, card, message, needsGoogle, recheck, saveToDrive, drive } = useChatClip({ plan: entry.plan, quoteId: entry.quoteId, client, retryReads: true });
  useEffect(() => { onState(entry.key, { phase, card, message, needsGoogle, recheck, saveToDrive, drive }); }, [entry.key, phase, card, message, needsGoogle, recheck, saveToDrive, drive, onState]);
  if (hidden || !inEstudioLibrary(phase)) return null;
  const label = estudioPhaseLabel(phase);
  const kind = estudioPieceKind(entry.plan, card);
  const kindLabel = { video: 'Vídeo', image: 'Imagen', voice: 'Voz en off', music: 'Música' }[kind];
  const detail = [kindLabel, estudioVideoDetail(entry.plan), label].filter(Boolean).join(' · ');
  return (
    <li>
      <button type="button" className={clsx('estudio-library-item', selected && 'is-selected')}
        aria-current={selected ? 'true' : undefined} onClick={() => onSelect(entry.key)}>
        <span className="estudio-library-icon" aria-hidden="true">{kind === 'video' ? <Icon name="video" size={18} /> : kind === 'image' ? <Icon name="image" size={18} />
          : kind === 'voice' ? <Mic size={18} strokeWidth={1.7} /> : <Music size={18} strokeWidth={1.7} />}</span>
        <span className="estudio-library-text">
          <strong>{entry.plan.title}</strong>
          {detail ? <small>{detail}</small> : null}
        </span>
        <span className={clsx('estudio-library-dot', phase === 'ready' ? 'is-ready' : 'is-busy')} aria-hidden="true" />
      </button>
    </li>
  );
}
