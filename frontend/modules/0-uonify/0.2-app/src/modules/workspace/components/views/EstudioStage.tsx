import { useState } from 'react';
import clsx from 'clsx';
import { Trash2, X } from 'lucide-react';
import { Icon } from '@/shared/ui';
import { estudioClipErrorCode } from '../../api/estudioClip';
import { setChatPanel } from '../../hooks/actions';
import { openGoogleConnection } from '../../hooks/connectionRequest';
import { drivePreviewUrl, driveFileViewUrl } from '../../model/estudioCard';
import { estudioPieceKind, estudioVideoDetail, type EstudioLibraryEntry } from '../../model/estudioLibrary';
import { useEstudioMediaSrc } from '../../model/estudioMediaCache';
import { CHAT_CLIP_DRIVE_NOTE, CHAT_CLIP_STALLED } from '../ConversationClipCard';
import { EstudioClipNotice } from '../EstudioClipNotice';
import { ConversationEstudioCard } from '../ConversationEstudioCard';
import { DELIVERY_FAILED_TEXT, EstudioDeliveryCard } from '../EstudioDeliveryCard';
import { estudioPhaseLabel, type EstudioClipView } from './EstudioLibraryItem';
import { EstudioPublishButton, estudioJobIdOf } from './EstudioPublish';
import '../../styles/conversation-estudio-cards.css';

/**
 * Centro de la pantalla del Estudio: el vídeo elegido en la Biblioteca. Si está listo, se reproduce aquí mismo con el
 * reproductor nativo del Drive del cliente (el mismo de la tarjeta del chat; solo al pulsar, nunca solo) y se puede
 * descargar. Si aún se crea o se guarda en su Drive, se ven las tarjetas honestas del chat; su «Comprobar de nuevo»
 * vuelve a leer el estado y no crea ni cobra nada.
 */
export function EstudioStage({ entry, view, onDelete, onClose }: {
  entry: EstudioLibraryEntry;
  view?: EstudioClipView;
  /** Papelera (boceto v3): borra la pieza tras confirmarlo. */
  onDelete?: () => Promise<void>;
  /** X (boceto v3): cierra la pieza y deja el centro libre. */
  onClose?: () => void;
}) {
  const [playing, setPlaying] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  // 14-12: mientras no se sirve la pieza, el tipo sale del plan (antes una imagen sin servir salía como «Vídeo»).
  const piece = estudioPieceKind(entry.plan, view?.card);
  const kind = view?.card?.mediaKind ?? (piece === 'image' ? 'image' : piece === 'video' ? 'video' : 'audio');
  const kindLabel = piece === 'image' ? 'Imagen' : piece === 'voice' ? 'Voz en off' : piece === 'music' ? 'Música' : kind === 'audio' ? 'Audio' : 'Vídeo';
  const remove = () => {
    if (!onDelete) return;
    setDeleting(true);
    setDeleteError(null);
    onDelete().catch(error => {
      setDeleting(false);
      setDeleteError(estudioClipErrorCode(error) === 'piece_busy'
        ? 'Se está creando. Podrás borrarla cuando termine.' : 'No se ha podido borrar. Inténtalo de nuevo.');
    });
  };
  const fileId = view?.phase === 'ready' ? view.card?.previewFileId : undefined;
  const download = view?.card?.downloadUrl ?? (fileId ? driveFileViewUrl(fileId) : undefined);
  const label = view ? estudioPhaseLabel(view.phase) : null;
  const detail = [kindLabel, estudioVideoDetail(entry.plan, true), label].filter(Boolean).join(' · ');
  const vertical = entry.plan.meta?.aspect === '9:16';

  // La copia ya bajada si está (sale al instante); si no, la URL normal.
  const publishJob = estudioJobIdOf(view?.card?.mediaUrl);
  const media = useEstudioMediaSrc(view?.phase === 'ready' ? view.card?.mediaUrl : undefined);
  let body;
  if (media && view?.card) {
    // 11-12-2026 (dueño): la pieza se ve al momento desde su Google Cloud; Drive es opcional.
    const card = view.card;
    body = (
      <>
        <div className={clsx('estudio-stage-player', vertical && 'is-vertical')}>
          {kind === 'image' ? <img className="estudio-media" src={media} alt={entry.plan.title} />
            : kind === 'audio' ? <audio className="estudio-media-audio" src={media} controls aria-label={entry.plan.title} />
              : <video className="estudio-media" src={media} controls playsInline preload="auto" aria-label={entry.plan.title} />}
        </div>
        {view.drive?.message ? <p className="estudio-stage-note" role="status">{view.drive.message}</p> : null}
        <div className="estudio-actions">
          {card.downloadUrl ? <a className="estudio-secondary" href={card.downloadUrl} download><Icon name="download" size={14} /> Descargar</a> : null}
          {card.previewFileId ? (
            <a className="estudio-secondary" href={driveFileViewUrl(card.previewFileId)} target="_blank" rel="noopener noreferrer"><Icon name="check" size={14} /> Ver en Drive</a>
          ) : view.saveToDrive ? (
            <button type="button" className="estudio-secondary" disabled={view.drive?.saving} onClick={view.saveToDrive}>
              <Icon name="upload-cloud" size={14} /> {view.drive?.saving ? 'Guardando en Drive…' : 'Guardar en Drive'}
            </button>
          ) : null}
          {card.cloudFolderUrl ? (
            <a className="estudio-secondary" href={card.cloudFolderUrl} target="_blank" rel="noopener noreferrer"><Icon name="external-link" size={14} /> Abrir carpeta en Cloud</a>
          ) : null}
          {/* Paso 8 del boceto v3: publicar el vídeo en las redes conectadas en Nexus. */}
          {kind === 'video' && publishJob ? <EstudioPublishButton jobId={publishJob} title={entry.plan.title} /> : null}
        </div>
      </>
    );
  } else if (fileId) {
    body = (
      <>
        <div className={clsx('estudio-stage-player', vertical && 'is-vertical')}>
          {playing ? <iframe src={drivePreviewUrl(fileId)} title={entry.plan.title} allow="autoplay" /> : (
            <button type="button" className="estudio-stage-play" onClick={() => setPlaying(true)} aria-label={`Reproducir «${entry.plan.title}»`}>
              <span className="estudio-player-play"><Icon name="play" size={24} /></span>
              <span className="estudio-stage-caption">{entry.plan.title}</span>
            </button>
          )}
        </div>
        <p className="estudio-stage-note">{CHAT_CLIP_DRIVE_NOTE}</p>
        {download ? (
          <div className="estudio-actions">
            <button type="button" className="estudio-secondary" onClick={() => window.open(download, '_blank', 'noopener')}>
              <Icon name="download" size={14} /> Descargar
            </button>
          </div>
        ) : null}
      </>
    );
  } else if (view?.phase === 'creating' && view.card) {
    body = <ConversationEstudioCard card={view.card} active={false} />;
  } else if (view?.phase === 'stalled') {
    body = <EstudioClipNotice eyebrow="No terminó" text={CHAT_CLIP_STALLED} />;
  } else if (view && (view.phase === 'delivering' || view.phase === 'deliveryFailed')) {
    body = <EstudioDeliveryCard eyebrow={label ?? 'Guardándose en tu Google Cloud'} text={view.message ?? (view.phase === 'deliveryFailed' ? DELIVERY_FAILED_TEXT : undefined)} onRecheck={view.recheck}
      onReconnect={view.needsGoogle ? () => { openGoogleConnection(); setChatPanel(true); } : undefined} />;
  } else {
    body = <p className="estudio-library-note" role="status">Comprobando tu vídeo…</p>;
  }

  return (
    <section className="estudio-stage" aria-labelledby="estudio-stage-title">
      <header className="estudio-stage-head">
        <span className="estudio-stage-icon" aria-hidden="true"><Icon name={kind === 'image' ? 'image' : 'video'} size={22} /></span>
        <div className="estudio-stage-titles">
          <h2 id="estudio-stage-title" title={entry.plan.title}>{entry.plan.title}</h2>
          <p>{detail}</p>
        </div>
        {onDelete || onClose ? (
          <div className="estudio-stage-tools">
            {onDelete ? (
              <button type="button" className="estudio-icon-button" aria-label="Borrar esta pieza" title="Borrar"
                aria-expanded={confirming} onClick={() => { setConfirming(true); setDeleteError(null); }} disabled={deleting}>
                <Trash2 size={18} strokeWidth={1.7} aria-hidden="true" />
              </button>
            ) : null}
            {onClose ? (
              <button type="button" className="estudio-icon-button" aria-label="Cerrar esta pieza" title="Cerrar" onClick={onClose}>
                <X size={18} strokeWidth={1.7} aria-hidden="true" />
              </button>
            ) : null}
          </div>
        ) : null}
      </header>
      {confirming ? (
        <div className="estudio-stage-confirm" role="alertdialog" aria-labelledby="estudio-delete-title">
          <p id="estudio-delete-title"><strong>¿Borrar «{entry.plan.title}»?</strong> Se quita de tu Biblioteca y de tu Google Cloud.
            Si la guardaste en Drive, esa copia se queda.</p>
          {deleteError ? <p className="estudio-stage-confirm-error" role="alert">{deleteError}</p> : null}
          <div className="estudio-actions">
            <button type="button" className="estudio-danger" onClick={remove} disabled={deleting}>{deleting ? 'Borrando…' : 'Borrar'}</button>
            <button type="button" className="estudio-secondary" onClick={() => setConfirming(false)} disabled={deleting}>Cancelar</button>
          </div>
        </div>
      ) : null}
      {body}
    </section>
  );
}
