import { useState } from 'react';
import clsx from 'clsx';
import { Icon } from '@/shared/ui';
import { drivePreviewUrl, driveFileViewUrl } from '../../model/estudioCard';
import { estudioVideoDetail, type EstudioLibraryEntry } from '../../model/estudioLibrary';
import { CHAT_CLIP_DRIVE_NOTE } from '../ConversationClipCard';
import { ConversationEstudioCard } from '../ConversationEstudioCard';
import { DELIVERY_FAILED_TEXT, EstudioDeliveryCard } from '../EstudioDeliveryCard';
import { estudioPhaseLabel, type EstudioClipView } from './EstudioLibraryItem';
import '../../styles/conversation-estudio-cards.css';

/**
 * Centro de la pantalla del Estudio: el vídeo elegido en la Biblioteca. Si está listo, se reproduce aquí mismo con el
 * reproductor nativo del Drive del cliente (el mismo de la tarjeta del chat; solo al pulsar, nunca solo) y se puede
 * descargar. Si aún se crea o se guarda en su Drive, se ven las tarjetas honestas del chat; su «Comprobar de nuevo»
 * vuelve a leer el estado y no crea ni cobra nada.
 */
export function EstudioStage({ entry, view }: { entry: EstudioLibraryEntry; view?: EstudioClipView }) {
  const [playing, setPlaying] = useState(false);
  const fileId = view?.phase === 'ready' ? view.card?.previewFileId : undefined;
  const download = view?.card?.downloadUrl ?? (fileId ? driveFileViewUrl(fileId) : undefined);
  const label = view ? estudioPhaseLabel(view.phase) : null;
  const detail = ['Vídeo', estudioVideoDetail(entry.plan, true), label].filter(Boolean).join(' · ');
  const vertical = entry.plan.meta?.aspect === '9:16';

  const media = view?.phase === 'ready' ? view.card?.mediaUrl : undefined;
  let body;
  if (media && view?.card) {
    // 11-12-2026 (dueño): la pieza se ve al momento desde su Google Cloud; Drive es opcional.
    const card = view.card;
    body = (
      <>
        <div className={clsx('estudio-stage-player', vertical && 'is-vertical')}>
          <video className="estudio-media" src={media} controls playsInline preload="metadata" aria-label={entry.plan.title} />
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
  } else if (view && (view.phase === 'delivering' || view.phase === 'deliveryFailed')) {
    body = <EstudioDeliveryCard eyebrow={label ?? 'Guardándose en tu Google Cloud'} text={view.message ?? (view.phase === 'deliveryFailed' ? DELIVERY_FAILED_TEXT : undefined)} onRecheck={view.recheck} />;
  } else {
    body = <p className="estudio-library-note" role="status">Comprobando tu vídeo…</p>;
  }

  return (
    <section className="estudio-stage" aria-labelledby="estudio-stage-title">
      <header className="estudio-stage-head">
        <span className="estudio-stage-icon" aria-hidden="true"><Icon name="video" size={22} /></span>
        <div className="estudio-stage-titles">
          <h2 id="estudio-stage-title">{entry.plan.title}</h2>
          <p>{detail}</p>
        </div>
      </header>
      {body}
    </section>
  );
}
