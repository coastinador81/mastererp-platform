import { useCallback, useEffect, useRef, useState } from 'react';
import clsx from 'clsx';
import { errorMessage } from '@/shared/api/client';
import { Icon } from '@/shared/ui';
import {
  httpEstudioMontageClient, montageMediaUrl, type EstudioMontageClient, type MontageStatus,
} from '../../api/estudioMontage';
import { formatSeconds } from '../../api/estudioProjects';
import { driveFileViewUrl } from '../../model/estudioCard';
import '../../styles/estudio-project-montage.css';

/** Escena del proyecto tal como entra en el vídeo unido (en orden). */
export interface MontageSceneThumb { title: string; thumb?: { url: string; kind: 'video' | 'image' } | null }

const POLL_MS = 2000;
const MAX_POLLS = 600; // ~20 min
const UNKNOWN = 'No he podido comprobar cómo va. Vuelve a comprobarlo en un momento; no tiene coste.';
const FAILED = 'No se pudo unir esta vez. No tiene coste; puedes volver a intentarlo.';

type StepId = 'escenas' | 'audio' | 'uniendo' | 'guardando';

/** En qué paso real está el montaje: lo dice el servidor (pieza que se prepara, motor o guardado en su Cloud). */
export function montageStep(status: MontageStatus | null): StepId {
  if (!status || status.state === 'plan') return 'escenas';
  if (status.state === 'delivering' || status.step === 'guardando') return 'guardando';
  if (status.step === 'montando') return 'uniendo';
  return status.pieceKind === 'voice' || status.pieceKind === 'music' ? 'audio' : 'escenas';
}

/**
 * «Vídeo unido» dentro de la pantalla del proyecto (16-12-2026). No es una tarjeta del chat: mientras se une enseña
 * a Uony trabajando con los pasos reales del montaje (cada escena se ilumina cuando entra) y, al terminar, solo el
 * reproductor con Descargar y la carpeta en su Google Cloud.
 */
export function EstudioProjectMontage({ montageId, scenes, withAudio, onSettled, client = httpEstudioMontageClient }: {
  montageId: string;
  scenes: MontageSceneThumb[];
  withAudio: boolean;
  /** Se llama una vez cuando un montaje que se estaba uniendo termina (unido o no). */
  onSettled?: () => void;
  client?: EstudioMontageClient;
}) {
  const [status, setStatus] = useState<MontageStatus | null>(null);
  const [error, setError] = useState<string | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const abort = useRef<AbortController | null>(null);
  const working = useRef(false);
  const settled = useRef(onSettled);
  useEffect(() => { settled.current = onSettled; }, [onSettled]);

  const stop = useCallback(() => {
    if (timer.current) { clearTimeout(timer.current); timer.current = null; }
    abort.current?.abort();
    abort.current = null;
  }, []);
  useEffect(() => stop, [stop]);

  const follow = useCallback((first?: Promise<MontageStatus>) => {
    stop();
    const ctrl = new AbortController();
    abort.current = ctrl;
    const pump = (attempt: number, read: Promise<MontageStatus>) => {
      read.then(next => {
        if (ctrl.signal.aborted) return;
        setError(null);
        setStatus(next);
        const busy = next.state === 'running' || next.state === 'delivering';
        if (working.current && !busy) settled.current?.();
        working.current = busy;
        if (!busy) return;
        if (attempt + 1 >= MAX_POLLS) { setError(UNKNOWN); return; }
        timer.current = setTimeout(() => pump(attempt + 1, client.status(montageId, ctrl.signal)), POLL_MS);
      }).catch(reason => {
        if (!ctrl.signal.aborted) setError(errorMessage(reason, UNKNOWN));
      });
    };
    pump(0, first ?? client.status(montageId, ctrl.signal));
  }, [client, montageId, stop]);

  useEffect(() => { follow(); }, [follow]);

  const retry = () => { setError(null); follow(client.start(montageId)); };
  const check = () => { setError(null); follow(); };

  if (error) {
    return (
      <div className="estudio-montage-box" role="alert">
        <p>{error}</p>
        <div className="estudio-actions"><button type="button" className="estudio-secondary" onClick={check}>Comprobar de nuevo</button></div>
      </div>
    );
  }
  if (!status) return <div className="estudio-montage-box" aria-busy="true"><p className="estudio-montage-muted">Comprobando tu vídeo unido…</p></div>;

  if (status.state === 'ready' && (status.hasMedia || status.fileId)) {
    const seconds = status.seconds ? `${formatSeconds(status.seconds)} s · ` : '';
    return (
      <div className="estudio-montage-box is-ready">
        {status.hasMedia ? (
          <video className="estudio-montage-video" src={montageMediaUrl(montageId)} controls playsInline preload="metadata" aria-label="Vídeo unido" />
        ) : null}
        <p className="estudio-montage-muted">{seconds}720p · Montaje de Uonify</p>
        <div className="estudio-actions">
          {status.hasMedia ? <a className="estudio-secondary" href={montageMediaUrl(montageId, true)} download><Icon name="download" size={14} /> Descargar</a> : null}
          {status.folderUrl ? <a className="estudio-secondary" href={status.folderUrl} target="_blank" rel="noopener noreferrer"><Icon name="external-link" size={14} /> Abrir carpeta en Cloud</a> : null}
          {!status.hasMedia && status.fileId ? <a className="estudio-secondary" href={driveFileViewUrl(status.fileId)} target="_blank" rel="noopener noreferrer"><Icon name="external-link" size={14} /> Ver en Drive</a> : null}
        </div>
      </div>
    );
  }

  if (status.state === 'failed' || status.state === 'plan') {
    return (
      <div className="estudio-montage-box">
        <p>{status.state === 'failed' ? (status.message ?? FAILED) : 'Este vídeo aún no se ha unido. No tiene coste.'}</p>
        <div className="estudio-actions"><button type="button" className="estudio-primary" onClick={retry}>{status.state === 'failed' ? 'Volver a unir' : 'Unir ahora'}</button></div>
      </div>
    );
  }

  return <MontageWorking status={status} scenes={scenes} withAudio={withAudio} />;
}

function MontageWorking({ status, scenes, withAudio }: { status: MontageStatus; scenes: MontageSceneThumb[]; withAudio: boolean }) {
  const current = montageStep(status);
  const steps: { id: StepId; label: string }[] = [
    { id: 'escenas', label: 'Preparando tus escenas' },
    ...(withAudio ? [{ id: 'audio' as const, label: 'Poniendo tu voz y tu música' }] : []),
    { id: 'uniendo', label: 'Uniendo el vídeo' },
    { id: 'guardando', label: 'Guardando en tu Google Cloud' },
  ];
  const at = steps.findIndex(step => step.id === current);
  // La escena que entra ahora: el servidor cuenta las piezas en orden (primero las escenas, luego voz y música).
  const working = current === 'escenas' && status.piece ? status.piece - 1 : current === 'escenas' ? 0 : scenes.length;
  const detail = current === 'escenas' && status.piece && status.pieces
    ? `Escena ${Math.min(status.piece, scenes.length)} de ${scenes.length}` : null;
  return (
    <div className="estudio-montage-box is-working" role="status" aria-live="polite">
      <p className="estudio-montage-head"><span className="estudio-montage-pulse" aria-hidden="true" /> Uony está uniendo tu vídeo</p>
      <div className="estudio-montage-bar" aria-hidden="true"><span style={{ width: `${Math.round(((at + 0.5) / steps.length) * 100)}%` }} /></div>
      <ol className="estudio-montage-steps">
        {steps.map((step, index) => (
          <li key={step.id} className={clsx(index < at && 'is-done', index === at && 'is-now')}>
            {index < at ? <Icon name="check" size={15} /> : index === at ? <Icon name="loader" size={15} className="estudio-spin" />
              : <span className="estudio-montage-dot" aria-hidden="true" />}
            <span>{step.label}{index === at && detail ? ` · ${detail}` : ''}</span>
          </li>
        ))}
      </ol>
      <ol className="estudio-montage-scenes" aria-label="Escenas">
        {scenes.map((scene, index) => (
          <li key={index} className={clsx(index < working && 'is-in', index === working && 'is-now')} title={scene.title}>
            {scene.thumb?.kind === 'image' ? <img src={scene.thumb.url} alt="" loading="lazy" />
              : scene.thumb ? <video src={`${scene.thumb.url}#t=0.5`} preload="metadata" muted playsInline /> : null}
            <span>{index + 1}</span>
          </li>
        ))}
      </ol>
      <p className="estudio-montage-muted">Suele tardar menos de un minuto. Puedes seguir trabajando; esto se actualiza solo.</p>
    </div>
  );
}
