import { useState } from 'react';
import clsx from 'clsx';
import { Icon } from '@/shared/ui';
import { drivePreviewUrl, driveFileViewUrl } from '../../model/estudioCard';
import { estudioVideoDetail, type EstudioLibraryEntry } from '../../model/estudioLibrary';
import { CHAT_CLIP_DRIVE_NOTE } from '../ConversationClipCard';
import { ConversationEstudioCard } from '../ConversationEstudioCard';
import { EstudioDeliveryCard } from '../EstudioDeliveryCard';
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

  let body;
  if (fileId) {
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
    body = <EstudioDeliveryCard eyebrow={label ?? 'Guardándose en tu Drive'} text={view.message ?? undefined} onRecheck={view.recheck} />;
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
