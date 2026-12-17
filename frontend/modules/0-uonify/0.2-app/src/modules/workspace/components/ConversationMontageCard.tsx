import { useCallback, useEffect, useRef, useState } from 'react';
import { errorMessage } from '@/shared/api/client';
import { Icon } from '@/shared/ui';
import { focusComposer } from '../hooks/actions';
import { httpEstudioMontageClient, montageMediaUrl, type EstudioMontageClient, type MontageStatus } from '../api/estudioMontage';
import type { EstudioCard } from '../model/estudioCard';
import { ConversationEstudioCard } from './ConversationEstudioCard';
import { EstudioClipNotice } from './EstudioClipNotice';
import '../styles/conversation-estudio-cards.css';

export const MONTAGE_FORMAT = 'Montaje';
const POLL_MS = 3000;
const MAX_POLLS = 400; // ~20 min
const UNKNOWN = 'No he podido comprobar tu montaje. Vuelve a comprobarlo en un momento.';
const FAILED = 'No se pudo montar esta vez. No tiene coste; puedes volver a intentarlo.';
const DRIVE_NOTE = 'Drive puede tardar unos minutos en dejar el vídeo listo para verse.';

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;

/** id opaco del montaje de una tarjeta «Para montar» de este hilo, o null si la tarjeta no es un montaje. */
export function montageIdOf(card: EstudioCard, clipThreadId: string): string | null {
  if (card.kind !== 'plan' || card.threadId !== clipThreadId || card.meta?.format !== MONTAGE_FORMAT) return null;
  return typeof card.quoteId === 'string' && UUID.test(card.quoteId) ? card.quoteId : null;
}

type Phase = 'checking' | 'plan' | 'starting' | MontageStatus['state'] | 'error';

/**
 * Tarjeta «Para montar» (11-12-2026): une las piezas listas del hilo con la voz y la música, sin coste. «Montar» es el
 * clic del cliente; después se sigue el estado («Montando», «Guardando en tu Google Cloud») hasta el vídeo en su Cloud,
 * que se reproduce en la propia tarjeta. Al recargar recupera su estado por el id del montaje.
 */
export function ConversationMontageCard({ card, montageId, active, inProject = false, client = httpEstudioMontageClient }: {
  card: EstudioCard; montageId: string; active: boolean; client?: EstudioMontageClient;
  /** Dentro de la pantalla del proyecto: sin «Cambiar» (se cambia desde sus escenas). */
  inProject?: boolean;
}) {
  const [phase, setPhase] = useState<Phase>('checking');
  const [status, setStatus] = useState<MontageStatus | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const abort = useRef<AbortController | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  const stop = useCallback(() => {
    if (timer.current) { clearTimeout(timer.current); timer.current = null; }
    abort.current?.abort();
    abort.current = null;
  }, []);
  useEffect(() => stop, [stop]);

  const apply = useCallback((next: MontageStatus) => {
    setStatus(next);
    setMessage(next.message ?? null);
    setPhase(next.state);
  }, []);

  const follow = useCallback((first?: MontageStatus) => {
    stop();
    const ctrl = new AbortController();
    abort.current = ctrl;
    const pump = (attempt: number, value?: MontageStatus) => {
      const read = value ? Promise.resolve(value) : client.status(montageId, ctrl.signal);
      read.then(next => {
        if (ctrl.signal.aborted) return;
        apply(next);
        if (next.state !== 'running' && next.state !== 'delivering') return;
        if (attempt + 1 >= MAX_POLLS) { setMessage(UNKNOWN); setPhase('error'); return; }
        timer.current = setTimeout(() => pump(attempt + 1), POLL_MS);
      }).catch(error => {
        if (ctrl.signal.aborted) return;
        setMessage(errorMessage(error, UNKNOWN));
        setPhase('error');
      });
    };
    pump(0, first);
  }, [client, montageId, apply, stop]);

  useEffect(() => { follow(); }, [follow]);

  const montar = useCallback(() => {
    if (phase !== 'plan' && phase !== 'failed') return;
    stop();
    const ctrl = new AbortController();
    abort.current = ctrl;
    setPhase('starting');
    setMessage(null);
    client.start(montageId, ctrl.signal)
      .then(next => { if (!ctrl.signal.aborted) follow(next); })
      .catch(error => {
        if (ctrl.signal.aborted) return;
        setMessage(errorMessage(error, UNKNOWN));
        setPhase('error');
      });
  }, [phase, client, montageId, follow, stop]);

  const pieces = card.scenes ?? [];
  const meta = { format: MONTAGE_FORMAT, durationSec: status?.seconds ? Math.round(status.seconds * 10) / 10 : undefined, resolution: '720p', engineLabel: 'Montaje de Uonify' };
  if (phase === 'ready' && status?.hasMedia) {
    const result: EstudioCard = {
      kind: 'result', threadId: card.threadId, title: card.title, meta,
      mediaUrl: montageMediaUrl(montageId), mediaKind: 'video', downloadUrl: montageMediaUrl(montageId, true),
      cloudFolderUrl: status.folderUrl ?? undefined,
      items: [{ index: 1, title: card.title, state: 'lista' }],
    };
    return <ConversationEstudioCard card={result} active={active} resultState={{ publish: false, change: inProject ? false : undefined }} />;
  }
  if (phase === 'ready' && status?.fileId) {
    const result: EstudioCard = {
      kind: 'result', threadId: card.threadId, title: card.title, previewFileId: status.fileId,
      meta,
      items: [{ index: 1, title: card.title, state: 'lista' }],
    };
    return <ConversationEstudioCard card={result} active={active} resultState={{ publish: false, note: DRIVE_NOTE }} />;
  }
  if (phase === 'running' || phase === 'delivering' || phase === 'starting') {
    const saving = phase === 'delivering';
    return (
      <section className="estudio-card" aria-label={`Montando: ${card.title}`} aria-live="polite">
        <p className="estudio-creating-head"><Icon name="loader" size={16} className="estudio-spin" />
          {saving ? 'Guardando el vídeo en tu Google Cloud' : 'Montando tu vídeo'}</p>
        <h3 className="estudio-title">{card.title}</h3>
        <p className="estudio-foot">Unos minutos. Puedes seguir trabajando; la tarjeta se actualiza sola.</p>
      </section>
    );
  }
  if (phase === 'failed' || phase === 'error') {
    const retry = phase === 'failed';
    return (
      <EstudioClipNotice eyebrow={retry ? 'No montado · sin coste' : 'Para montar'} title={card.title}
        text={message ?? (retry ? FAILED : UNKNOWN)} alert={!retry}>
        {active ? <>
          <button type="button" className="estudio-primary" onClick={retry ? montar : () => follow()}>{retry ? 'Volver a montar' : 'Comprobar de nuevo'}</button>
          {inProject ? null : <button type="button" className="estudio-secondary" onClick={focusComposer}>Cambiar</button>}
        </> : null}
      </EstudioClipNotice>
    );
  }
  return (
    <section className="estudio-card" aria-label={`Para montar: ${card.title}`}>
      <p className="estudio-eyebrow">Para montar</p>
      <h3 className="estudio-title">{card.title}</h3>
      <p className="estudio-meta">{[MONTAGE_FORMAT, `${pieces.length} ${pieces.length === 1 ? 'pieza' : 'piezas'}`, '720p'].join(' · ')}</p>
      <div className="estudio-scenes">
        {pieces.map(scene => (
          <div key={scene.index} className="estudio-scene">
            <span className="estudio-scene-index">{scene.index}</span>
            <div className="estudio-scene-main"><strong>{scene.title}</strong>{scene.subtitle ? <span>{scene.subtitle}</span> : null}</div>
          </div>
        ))}
      </div>
      <p className="estudio-cost"><strong>Sin coste</strong> · montar no gasta nada de tu proyecto</p>
      {active ? (
        <div className="estudio-actions">
          <button type="button" className="estudio-primary" disabled={phase !== 'plan'} onClick={montar}>Montar</button>
          <button type="button" className="estudio-secondary" onClick={focusComposer}>Cambiar</button>
        </div>
      ) : null}
    </section>
  );
}
