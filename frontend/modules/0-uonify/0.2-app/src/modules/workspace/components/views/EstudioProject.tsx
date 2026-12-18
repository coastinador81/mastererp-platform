import { useCallback, useEffect, useRef, useState } from 'react';
import clsx from 'clsx';
import { Layers, Maximize2, Mic, Music, Scissors, X } from 'lucide-react';
import { errorMessage } from '@/shared/api/client';
import { Icon } from '@/shared/ui';
import { clipMediaUrl } from '../../api/estudioClip';
import { startMontage } from '../../api/estudioMontage';
import {
  ESTUDIO_PROJECT_STATE_LABEL, estudioProjectDetail, extendEstudioProject, getEstudioProject, prepareEstudioProjectMontage,
  editEstudioScene, formatSeconds, reorderEstudioScenes, setEstudioProjectAudio, trimEstudioScene, type EstudioProject, type EstudioProjectScene,
} from '../../api/estudioProjects';
import type { EstudioPieceKind } from '../../model/estudioLibrary';
import { useWorkspaceStore } from '../../hooks/workspaceStore';
import { EstudioProjectMontage } from './EstudioProjectMontage';
import { EstudioProjectScenes } from './EstudioProjectScenes';
import { followEstudioThread, setChatPanel } from '../../hooks/actions';
import { sendPrompt } from '../../hooks/conversation';
import '../../styles/estudio-project.css';

/** Una pieza lista de la Biblioteca que se puede usar en el proyecto (Alargar, Voz y música). */
export interface EstudioReadyPiece { quoteId: string; title: string; kind: EstudioPieceKind }

type Tool = 'alargar' | 'recortar' | 'voz' | 'unir' | null;
const POLL_MS = 10000;

const sceneState = (scene: EstudioProjectScene): string => {
  if (scene.state === 'lista') return scene.trim ? `${fmt(scene.trim.outSec - scene.trim.inSec)} s · recortada` : `${scene.durationSec} s`;
  if (scene.state === 'imagen_lista') return 'imagen lista';
  if (scene.state === 'creandose') return 'creándose…';
  if (scene.state === 'fallida') return 'falló';
  if (scene.state === 'guardado_pendiente') return 'guardándose';
  return 'sin crear';
};

const fmt = formatSeconds;

/** La pieza elegida de la escena que se ve en la vista previa: el vídeo si está listo; si no, la imagen. */
/** Relee la conversación: el aviso de Uony sobre el vídeo unido aparece o cambia su texto. */
const refreshHistory = () => useWorkspaceStore.getState().retryHistory?.();

function sceneMedia(scene: EstudioProjectScene | undefined): { url: string; kind: 'video' | 'image' } | null {
  if (!scene) return null;
  const ready = (kind: 'video' | 'imagen') => scene.versions.find(v => v.kind === kind && v.chosen && v.state === 'lista' && v.jobId);
  const video = ready('video');
  if (video?.jobId) return { url: clipMediaUrl(video.jobId), kind: 'video' };
  const image = ready('imagen');
  return image?.jobId ? { url: clipMediaUrl(image.jobId), kind: 'image' } : null;
}

/**
 * Proyecto abierto en el Estudio (boceto v3, pasos 6 y 7, 15-12-2026): cabecera, vista previa de la escena elegida,
 * la fila de escenas y las herramientas Alargar, Recortar, Unir y Voz y música. Todo se edita con el montaje de
 * Uonify y no tiene coste; crear un plano nuevo sigue siendo el «Crear» del cliente en el chat con Uony.
 */
export function EstudioProjectStage({ projectId, pieces, version, onClose, onChanged }: {
  projectId: string;
  pieces: EstudioReadyPiece[];
  /** 18-12-2026: cambia cuando la Biblioteca ve el proyecto distinto (Uony enlazó o terminó una escena): se relee. */
  version?: string;
  onClose?: () => void;
  /** Tras cada cambio guardado: la Biblioteca vuelve a leer sus proyectos (escenas, duración y estado al día). */
  onChanged?: () => void;
}) {
  const [project, setProject] = useState<EstudioProject | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [sceneId, setSceneId] = useState<string | null>(null);
  const [tool, setTool] = useState<Tool>(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [montageId, setMontageId] = useState<string | null>(null);

  const load = useCallback((signal?: AbortSignal) => getEstudioProject(projectId, signal)
    .then(next => { setProject(next); setError(null); })
    .catch(reason => { if (!signal?.aborted) setError(errorMessage(reason, 'No se ha podido abrir el proyecto.')); }), [projectId]);

  useEffect(() => {
    const ctrl = new AbortController();
    void load(ctrl.signal);
    return () => ctrl.abort();
  }, [load]);

  const shownVersion = useRef(version);
  useEffect(() => {
    if (shownVersion.current === version) return;
    shownVersion.current = version;
    void load();
  }, [version, load]);

  // Mientras alguna escena se crea, se vuelve a leer sola (sin crear ni cobrar nada).
  const creating = project?.state === 'creandose';
  useEffect(() => {
    if (!creating) return;
    const timer = setInterval(() => { void load(); }, POLL_MS);
    return () => clearInterval(timer);
  }, [creating, load]);

  const run = async (action: () => Promise<EstudioProject>, done?: string) => {
    setBusy(true); setNotice(null);
    try {
      setProject(await action());
      onChanged?.();
      if (done) setNotice(done);
      return true;
    } catch (reason) {
      setNotice(errorMessage(reason, 'No se ha podido guardar. Inténtalo de nuevo.'));
      return false;
    } finally {
      setBusy(false);
    }
  };

  if (!project) {
    return (
      <section className="estudio-stage" aria-busy={!error}>
        <p className="estudio-library-note" role={error ? 'alert' : 'status'}>{error ?? 'Abriendo el proyecto…'}</p>
      </section>
    );
  }

  const scenes = project.scenes;
  const scene = scenes.find(s => s.id === sceneId) ?? scenes[0];
  const media = sceneMedia(scene);
  const ready = scenes.filter(s => sceneMedia(s));
  const lastMontage = montageId ?? project.montageId ?? null;
  const total = scenes.reduce((sum, s) => sum + (s.trim ? s.trim.outSec - s.trim.inSec : s.durationSec), 0);
  const choose = (next: Tool) => { setTool(current => (current === next ? null : next)); setNotice(null); };

  const unir = async () => {
    setBusy(true); setNotice(null);
    try {
      // La conversación abierta: allí Uony dice «Estoy uniendo tus escenas…» y deja el vídeo al terminar.
      const prepared = await prepareEstudioProjectMontage(project.id, useWorkspaceStore.getState().activeThreadId);
      // Primero arranca y después se enseña: si se leyera antes, lo vería sin empezar y no lo seguiría.
      await startMontage(prepared.montageId);
      setProject(prepared.project);
      setMontageId(prepared.montageId);
      setTool(null);
      refreshHistory();
      onChanged?.();
    } catch (reason) {
      setNotice(errorMessage(reason, 'No se ha podido unir ahora. No tiene coste; inténtalo de nuevo.'));
    } finally {
      setBusy(false);
    }
  };

  // «Crear esta escena» (17-12-2026): se lo pide a Uony en la conversación del proyecto; Uony prepara la tarjeta con
  // su precio y nada se crea ni se cobra sin el «Crear» del cliente.
  const createScene = (target: EstudioProjectScene) => {
    if (project.threadId) followEstudioThread(project.threadId);
    setChatPanel(true);
    sendPrompt(`Crea la escena ${target.position} «${target.title}» del proyecto «${project.title}».`);
    setNotice('Uony está preparando la escena en el chat; pulsa «Crear» en su tarjeta cuando te parezca bien el precio.');
  };
  // Herramientas sin nada sobre lo que actuar: se ven apagadas y dicen por qué (antes Recortar «no hacía nada»).
  const hasVideo = scenes.some(s => sceneMedia(s)?.kind === 'video');
  const extendable = pieces.some(p => p.kind === 'video' || p.kind === 'image');

  const montageScenes = scenes.map(s => ({ title: s.title, thumb: sceneMedia(s) }));

  return (
    <section className="estudio-stage estudio-project" aria-labelledby="estudio-project-title">
      <header className="estudio-stage-head">
        <span className="estudio-stage-icon" aria-hidden="true"><Icon name="video" size={22} /></span>
        <div className="estudio-stage-titles">
          <h2 id="estudio-project-title" title={project.title}>{project.title}</h2>
          <p>{estudioProjectDetail(project)}</p>
          <span className={clsx('estudio-project-badge', `is-${project.state}`)}>{ESTUDIO_PROJECT_STATE_LABEL[project.state]}</span>
        </div>
        {onClose ? (
          <div className="estudio-stage-tools">
            <button type="button" className="estudio-icon-button" aria-label="Cerrar el proyecto" title="Cerrar" onClick={onClose}>
              <X size={18} strokeWidth={1.7} aria-hidden="true" />
            </button>
          </div>
        ) : null}
      </header>

      <ScenePreview key={scene?.id ?? 'vacio'} scene={scene} media={media} vertical={project.aspect === '9:16'} />

      <div className="estudio-project-bar">
        <h3>Escenas</h3>
        <div className="estudio-project-tools" role="toolbar" aria-label="Editar el proyecto">
          <ToolButton active={tool === 'alargar'} onClick={() => choose('alargar')} icon={<Maximize2 size={15} aria-hidden="true" />} label="Alargar"
            disabledReason={extendable ? undefined : 'Aún no tienes vídeos ni imágenes listos para añadir'} />
          <ToolButton active={tool === 'recortar'} onClick={() => choose('recortar')} icon={<Scissors size={15} aria-hidden="true" />} label="Recortar"
            disabledReason={hasVideo ? undefined : 'Primero crea el vídeo de una escena; luego podrás recortarlo'} />
          <ToolButton active={tool === 'unir'} onClick={() => choose('unir')} icon={<Layers size={15} aria-hidden="true" />} label="Unir" />
          <ToolButton active={tool === 'voz'} onClick={() => choose('voz')} icon={<Mic size={15} aria-hidden="true" />} label="Voz y música" />
        </div>
      </div>

      {tool === 'alargar' ? (
        <ExtendPanel pieces={pieces.filter(p => p.kind === 'video' || p.kind === 'image')} busy={busy}
          onAdd={piece => run(() => extendEstudioProject(project.id, piece.quoteId, piece.title.slice(0, 80)),
            `«${piece.title}» se ha añadido al final como escena ${scenes.length + 1}.`)} />
      ) : null}
      {tool === 'recortar' ? (
        <TrimPanel key={scene?.id} scene={scene} media={media} busy={busy}
          onSave={trim => run(() => trimEstudioScene(project.id, scene!.id, trim),
            trim ? 'Recorte guardado. Se aplica al unir las escenas.' : 'Recorte quitado.')} />
      ) : null}
      {tool === 'voz' ? (
        <AudioPanel project={project} pieces={pieces} busy={busy}
          onChange={audio => run(() => setEstudioProjectAudio(project.id, audio), 'Guardado. Sonará debajo al unir las escenas.')} />
      ) : null}
      {tool === 'unir' ? (
        <div className="estudio-project-panel">
          <p><strong>Unir {scenes.length === 1 ? 'la escena' : `las ${scenes.length} escenas`}</strong> en un solo vídeo de unos {fmt(total)} s,
            en este orden{project.voiceQuoteId || project.musicQuoteId ? ', con tu voz y tu música debajo' : ''}. Sin coste.</p>
          {ready.length < scenes.length ? (
            <p className="estudio-project-warn">{scenes.length - ready.length === 1 ? 'Falta 1 escena' : `Faltan ${scenes.length - ready.length} escenas`} por crear.
              Pídeselas a Uony en el chat; al unir hacen falta todas.</p>
          ) : null}
          <div className="estudio-actions">
            <button type="button" className="estudio-primary" disabled={busy || ready.length < scenes.length || !scenes.length} onClick={unir}>
              {busy ? 'Preparando…' : `Unir ${scenes.length === 1 ? 'la escena' : `${scenes.length} escenas`}`}
            </button>
          </div>
        </div>
      ) : null}
      {notice ? <p className="estudio-project-notice" role="status">{notice}</p> : null}

      <EstudioProjectScenes project={project} selectedId={scene?.id} busy={busy} thumbOf={sceneMedia} stateOf={sceneState}
        onSelect={setSceneId}
        onReorder={ids => run(() => reorderEstudioScenes(project.id, ids), 'Orden guardado. Así irán al unir las escenas.')}
        onEdit={(id, fields) => run(() => editEstudioScene(project.id, id, fields), 'Escena guardada.')}
        onCreate={createScene} />

      {lastMontage ? (
        <div className="estudio-project-montage">
          <h3>Vídeo unido</h3>
          <EstudioProjectMontage key={lastMontage} montageId={lastMontage} scenes={montageScenes}
            withAudio={!!(project.voiceQuoteId || project.musicQuoteId)} onSettled={refreshHistory} />
        </div>
      ) : null}
    </section>
  );
}

function ToolButton({ active, onClick, icon, label, disabledReason }: {
  active: boolean; onClick: () => void; icon: React.ReactNode; label: string; disabledReason?: string;
}) {
  return (
    <button type="button" className={clsx('estudio-secondary', active && 'is-active')} aria-pressed={active} onClick={onClick}
      disabled={!!disabledReason} title={disabledReason}>
      {icon} {label}
    </button>
  );
}

/** Vista previa de la escena: si tiene recorte, empieza en su inicio y se para en su fin. */
function ScenePreview({ scene, media, vertical }: { scene?: EstudioProjectScene; media: ReturnType<typeof sceneMedia>; vertical: boolean }) {
  const ref = useRef<HTMLVideoElement>(null);
  const trim = scene?.trim;
  const onLoaded = () => { if (ref.current && trim) ref.current.currentTime = trim.inSec; };
  const onTime = () => {
    const video = ref.current;
    if (video && trim && video.currentTime >= trim.outSec) { video.pause(); video.currentTime = trim.inSec; }
  };
  return (
    <div className={clsx('estudio-stage-player', 'estudio-project-preview', vertical && 'is-vertical', !media && 'is-empty')}>
      {media?.kind === 'image' ? <img className="estudio-media" src={media.url} alt={scene?.title ?? ''} />
        : media ? <video ref={ref} className="estudio-media" src={media.url} controls playsInline preload="auto"
          aria-label={scene?.title} onLoadedMetadata={onLoaded} onTimeUpdate={onTime} />
          : <p className="estudio-project-empty">{scene ? `Escena ${scene.position} · ${scene.title}: ${sceneState(scene)}.` : 'Este proyecto aún no tiene escenas.'}
            {scene && scene.state !== 'creandose' ? <small>Pulsa «Crear esta escena» debajo y Uony te la prepara en el chat.</small> : null}</p>}
      {scene && media ? <span className="estudio-project-caption">Escena {scene.position} · {scene.title}</span> : null}
    </div>
  );
}

function ExtendPanel({ pieces, busy, onAdd }: { pieces: EstudioReadyPiece[]; busy: boolean; onAdd: (piece: EstudioReadyPiece) => void }) {
  if (!pieces.length) {
    return <div className="estudio-project-panel"><p>Aún no tienes vídeos ni imágenes listos en tu Biblioteca para añadir.</p></div>;
  }
  return (
    <div className="estudio-project-panel">
      <p><strong>Alargar:</strong> añade al final un vídeo o una imagen que ya tengas creados. Sin coste.</p>
      <ul className="estudio-project-picks">
        {pieces.map(piece => (
          <li key={piece.quoteId}>
            <span><Icon name={piece.kind === 'image' ? 'image' : 'video'} size={15} /> {piece.title}</span>
            <button type="button" className="estudio-secondary" disabled={busy} onClick={() => onAdd(piece)}>Añadir</button>
          </li>
        ))}
      </ul>
    </div>
  );
}

function TrimPanel({ scene, media, busy, onSave }: {
  scene?: EstudioProjectScene; media: ReturnType<typeof sceneMedia>; busy: boolean;
  onSave: (trim: { inSec: number; outSec: number } | null) => void;
}) {
  const length = scene?.durationSec ?? 8;
  const [start, setStart] = useState(scene?.trim?.inSec ?? 0);
  const [end, setEnd] = useState(scene?.trim?.outSec ?? length);
  if (!scene || media?.kind !== 'video') {
    return <div className="estudio-project-panel"><p>Elige abajo una escena con su vídeo listo para recortarla.</p></div>;
  }
  const valid = end - start >= 0.5 && start >= 0 && end <= length;
  const current = () => (document.querySelector('.estudio-project-preview video') as HTMLVideoElement | null)?.currentTime ?? 0;
  return (
    <div className="estudio-project-panel">
      <p><strong>Recortar la escena {scene.position}:</strong> elige qué tramo entra al unir. El vídeo original no se toca.</p>
      <div className="estudio-project-trim">
        <label>Inicio (s)
          <input type="number" min={0} max={length} step={0.1} value={start} onChange={e => setStart(Number(e.target.value))} />
        </label>
        <button type="button" className="estudio-secondary" onClick={() => setStart(Math.round(current() * 10) / 10)}>Inicio aquí</button>
        <label>Fin (s)
          <input type="number" min={0} max={length} step={0.1} value={end} onChange={e => setEnd(Number(e.target.value))} />
        </label>
        <button type="button" className="estudio-secondary" onClick={() => setEnd(Math.round(current() * 10) / 10)}>Fin aquí</button>
      </div>
      {!valid ? <p className="estudio-project-warn">El fin tiene que ir al menos medio segundo después del inicio, dentro de los {length} s.</p> : null}
      <div className="estudio-actions">
        <button type="button" className="estudio-primary" disabled={busy || !valid} onClick={() => onSave({ inSec: start, outSec: end })}>
          Guardar recorte ({fmt(Math.max(0, end - start))} s)
        </button>
        {scene.trim ? <button type="button" className="estudio-secondary" disabled={busy} onClick={() => onSave(null)}>Quitar recorte</button> : null}
      </div>
    </div>
  );
}

function AudioPanel({ project, pieces, busy, onChange }: {
  project: EstudioProject; pieces: EstudioReadyPiece[]; busy: boolean;
  onChange: (audio: { voiceQuoteId?: string | null; musicQuoteId?: string | null }) => void;
}) {
  const voices = pieces.filter(p => p.kind === 'voice');
  const music = pieces.filter(p => p.kind === 'music');
  const select = (label: string, icon: React.ReactNode, list: EstudioReadyPiece[], value: string | null | undefined, field: 'voiceQuoteId' | 'musicQuoteId') => (
    <label className="estudio-project-audio">
      <span>{icon} {label}</span>
      <select value={value ?? ''} disabled={busy} onChange={e => onChange({ [field]: e.target.value || null })}>
        <option value="">{list.length ? 'Sin ' + label.toLowerCase() : `Aún no tienes ${label.toLowerCase()} lista`}</option>
        {list.map(p => <option key={p.quoteId} value={p.quoteId}>{p.title}</option>)}
        {value && !list.some(p => p.quoteId === value) ? <option value={value}>La elegida antes</option> : null}
      </select>
    </label>
  );
  return (
    <div className="estudio-project-panel">
      <p><strong>Voz y música:</strong> suenan debajo de todo el vídeo al unir las escenas. La música baja sola si hay voz. Sin coste.</p>
      {select('Voz en off', <Mic size={15} aria-hidden="true" />, voices, project.voiceQuoteId, 'voiceQuoteId')}
      {select('Música', <Music size={15} aria-hidden="true" />, music, project.musicQuoteId, 'musicQuoteId')}
      {!voices.length || !music.length ? <p className="estudio-project-hint">Pídele a Uony en el chat una voz en off o una música y aparecerán aquí.</p> : null}
    </div>
  );
}
