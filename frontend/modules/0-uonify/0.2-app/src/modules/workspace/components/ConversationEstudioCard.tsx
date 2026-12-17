import { useEffect, useState } from 'react';
import clsx from 'clsx';
import { Icon, registerIcon } from '@/shared/ui';
import { drivePreviewUrl, driveFileViewUrl, type EstudioCard, type EstudioItem, type EstudioScene, type EstudioTag, type EstudioSceneState } from '../model/estudioCard';
import { sendPrompt } from '../hooks/conversation';
import { focusComposer } from '../hooks/actions';
import { EstudioViewer } from './EstudioViewer';
import '../styles/conversation-estudio-cards.css';
import '../styles/estudio-responsive.css';
import { prefetchEstudioMedia, useEstudioMediaSrc } from '../model/estudioMediaCache';

// El pin de ubicación no está en el set de serie; se registra una vez al cargar.
registerIcon('map-pin', '<path d="M20 10c0 4.4-8 12-8 12s-8-7.6-8-12a8 8 0 0 1 16 0Z"/><circle cx="12" cy="10" r="3"/>');

const TAG_ICON: Record<EstudioTag['type'], string | null> = { persona: null, producto: 'package', lugar: 'map-pin', estilo: 'palette' };
// `entregando`/`entregaPendiente` (F10): el vídeo ya se generó (y se cobró), queda la entrega al Drive. Rótulos
// HONESTOS: NUNCA «sin coste» (ese solo en `fallida`, fallo sin gasto). Literales aprobados por el dueño (29-10-2026).
const STATE_LABEL: Record<EstudioSceneState, string> = { enCola: 'En cola', creandose: 'Creando', lista: 'Lista', fallida: 'No creada · sin coste', incierta: 'Sin confirmar · sin coste', entregando: 'Guardándose en tu Google Cloud', entregaPendiente: 'Guardado pendiente' };

// Motor de Google SIEMPRE genérico al cliente (D-PROTECCION-INGENIERIA-INVERSA,
// decisión del dueño 23-10): nunca el modelo/versión exactos en pantalla. Defensa
// en profundidad: aunque el backend mande engineLabel con el nombre real, aquí se
// muestra el genérico según el medio de la tarjeta.
function isImage(card: EstudioCard): boolean {
  // La imagen de Nano Banana (10-12) viaja como tarjeta «plan»/«creating»/«result» con formato «Imagen».
  return card.kind === 'images' || (card.meta ?? card.imageMeta)?.format === 'Imagen';
}
function isAudio(card: EstudioCard): boolean {
  // Voz en off y música (10-12): tarjeta «plan»/«creating»/«result» con formato «Voz en off» o «Música».
  const format = (card.meta ?? card.imageMeta)?.format;
  return format === 'Voz en off' || format === 'Música';
}
// 11-12: el titular de «creando» dice qué pieza se crea (antes decía «vídeo» también en imagen y audio).
function creatingLabel(card: EstudioCard): string {
  const format = (card.meta ?? card.imageMeta)?.format;
  if (format === 'Voz en off') return 'Creando tu voz en off';
  if (format === 'Música') return 'Creando tu música';
  return isImage(card) ? 'Creando tu imagen' : 'Creando tu vídeo';
}
function engineLabel(card: EstudioCard): string {
  // Montaje (11-12-2026): no es IA; la suite de montaje nunca se nombra al cliente.
  if ((card.meta ?? card.imageMeta)?.format === 'Montaje') return 'Montaje de Uonify';
  if (isAudio(card)) return 'Audio con IA de Google';
  return isImage(card) ? 'Imagen con IA de Google' : 'Vídeo con IA de Google';
}

// El precio llega como decimal con punto («0.36», máquina) o ya con coma; se muestra con coma decimal (ES).
function formatEur(value: string): string {
  return value.replace('.', ',');
}

/** Línea de metadatos «Vídeo rápido · 3 escenas · 24 s · 16:9 · 720p · Vídeo con IA de Google». */
function metaLine(card: EstudioCard): string {
  const m = card.meta ?? card.imageMeta;
  if (!m) return '';
  const parts: string[] = [];
  if (m.format) parts.push(m.format);
  if (m.scenes) parts.push(`${m.scenes} ${m.scenes === 1 ? 'escena' : 'escenas'}`);
  if (m.durationSec) parts.push(`${m.durationSec.toLocaleString('es-ES')} s`);
  if (m.aspect) parts.push(m.aspect);
  if (m.resolution) parts.push(m.resolution);
  parts.push(engineLabel(card));
  return parts.join(' · ');
}

function Tag({ tag }: { tag: EstudioTag }) {
  const icon = TAG_ICON[tag.type];
  return (
    <span className="estudio-tag">
      {icon ? <Icon name={icon} size={13} /> : <span className="estudio-tag-initial" aria-hidden="true">{tag.label.slice(0, 1).toUpperCase()}</span>}
      {tag.label}
    </span>
  );
}

function SceneRow({ scene }: { scene: EstudioScene }) {
  return (
    <div className="estudio-scene">
      <span className="estudio-scene-index">{scene.index}</span>
      <div className="estudio-scene-main">
        <strong>{scene.title}</strong>
        {scene.subtitle ? <span>{scene.subtitle}</span> : null}
      </div>
      {scene.tags?.length ? <div className="estudio-scene-tags">{scene.tags.map((tag, i) => <Tag key={i} tag={tag} />)}</div> : null}
    </div>
  );
}

function StateMark({ state }: { state: EstudioSceneState }) {
  if (state === 'lista') return <span className="estudio-state is-ok"><Icon name="check-circle" size={15} />{STATE_LABEL.lista}</span>;
  if (state === 'creandose') return <span className="estudio-state is-work"><Icon name="loader" size={15} className="estudio-spin" />{STATE_LABEL.creandose}</span>;
  // Entrega al Drive en curso: trabajo (girando), tono neutro; el vídeo ya existe, se está guardando.
  if (state === 'entregando') return <span className="estudio-state is-work"><Icon name="loader" size={15} className="estudio-spin" />{STATE_LABEL.entregando}</span>;
  // Fallo/incierto/entrega-pendiente: tono neutro y tranquilizador, no alarma roja. «sin coste» solo en `fallida`.
  if (state === 'fallida') return <span className="estudio-state">{STATE_LABEL.fallida}</span>;
  if (state === 'incierta') return <span className="estudio-state">{STATE_LABEL.incierta}</span>;
  if (state === 'entregaPendiente') return <span className="estudio-state">{STATE_LABEL.entregaPendiente}</span>;
  return <span className="estudio-state">{STATE_LABEL.enCola}</span>;
}

function ItemThumb({ item }: { item: EstudioItem }) {
  if (item.state === 'lista') return <span className="estudio-thumb is-ready"><Icon name="play" size={18} /></span>;
  if (item.state === 'creandose' || item.state === 'entregando') return <span className="estudio-thumb"><Icon name="loader" size={16} className="estudio-spin" /></span>;
  if (item.state === 'fallida' || item.state === 'incierta') return <span className="estudio-thumb"><Icon name="x" size={16} /></span>;
  // entregaPendiente y en cola: reloj neutro (sin «x» de fallo: el vídeo existe / está por empezar).
  return <span className="estudio-thumb"><Icon name="clock" size={16} /></span>;
}

/** Acciones inyectables de la tarjeta. «Crear» solo existe con `onCreate`, que cablea el clip del motor 090
 *  (authorize→confirmations, el clic del cliente): ya no hay vía por la conversación («Sí, crea la pieza.»), porque
 *  el 090 solo acepta la confirmación del cliente. Sin `onCreate`, «Crear» queda desactivado. «Cambiar» y
 *  «Publicar» siguen con su vía de siempre si no se pasan. */
export interface EstudioCardHandlers {
  onCreate?: () => void;
  onChange?: () => void;
  onPublish?: () => void;
}

/** Estado de la tarjeta «Para crear» que pinta quien la cablea: `busy` desactiva «Crear» mientras se comprueba la
 *  cotización o se autoriza (sin dobles clics); `note` sustituye la línea del precio (p. ej., una cotización
 *  caducada) y quita «Crear»: la nota guía a pedir el precio de nuevo, sin un botón que no hace nada (decisión del
 *  dueño del 02-12-2026). */
export interface EstudioPlanState { busy?: boolean; note?: string }

/** Opciones de la tarjeta de resultado que pinta quien la cablea. Hoy solo las usa la del vídeo del chat
 *  (ConversationClipCard), por decisión del dueño del 02-12-2026: `publish: false` quita «Publicar» de la tarjeta y de
 *  su vista ampliada, porque ahí no haría nada (ese vídeo aún no tiene forma de publicarse), y `note` añade una línea
 *  bajo los metadatos. Sin ellas, la tarjeta de resultado es la de siempre. */
export interface EstudioResultState {
  publish?: boolean;
  /** false: sin «Cambiar una escena» (el vídeo unido de un proyecto se cambia desde sus escenas). */
  change?: boolean;
  note?: string;
  /** «Guardar en Drive» (11-12-2026): opcional, la pieza ya está en su Google Cloud. */
  onSaveDrive?: () => void;
  driveSaving?: boolean;
  driveMessage?: string | null;
}

/** Tarjeta del Estudio en el chat. Los datos vienen del backend (card-safe); las
 *  acciones usan las rutas del clip, la conversación (sendPrompt) o abren el visor; nada se simula. */
export function ConversationEstudioCard({ card, active, handlers, planState, resultState }: { card: EstudioCard; active: boolean; handlers?: EstudioCardHandlers; planState?: EstudioPlanState; resultState?: EstudioResultState }) {
  const [viewer, setViewer] = useState(false);
  const [playing, setPlaying] = useState(false);
  // 12-12-2026: la pieza se baja en segundo plano; al volver a verla (aquí, en el visor o en la Biblioteca) sale al instante.
  const cardMedia = useEstudioMediaSrc(card.mediaUrl);
  useEffect(() => { prefetchEstudioMedia([card.mediaUrl]); }, [card.mediaUrl]);
  const onCreate = handlers?.onCreate;
  const canCreate = active && !!onCreate && typeof card.maxEur === 'string' && !planState?.busy && !planState?.note;
  const openViewer = () => setViewer(true);
  const onChange = handlers?.onChange ?? focusComposer;
  const onPublish = handlers?.onPublish;

  if (card.kind === 'plan') {
    return (
      <section className="estudio-card" aria-label={`Plan del Estudio: ${card.title}`}>
        <p className="estudio-eyebrow">Para crear</p>
        <h3 className="estudio-title">{card.title}</h3>
        {card.meta ? <p className="estudio-meta">{metaLine(card)}</p> : null}
        <div className="estudio-scenes">{card.scenes?.map(scene => <SceneRow key={scene.index} scene={scene} />)}</div>
        <p className="estudio-cost">
          {planState?.note
            ? <span className="estudio-cost-pending">{planState.note}</span>
            : typeof card.maxEur === 'string'
              ? <><strong>Como máximo ≈ {formatEur(card.maxEur)} €</strong> · lo paga tu proyecto de Google</>
              : <span className="estudio-cost-pending">Te digo el precio exacto antes de empezar.</span>}
        </p>
        {/* Sin «o contesta «sí»»: solo el clic en «Crear» crea el vídeo y gasta. Lo decidió el dueño el 02-12-2026
            («Sí, solo el clic») y lo recogen el apartado 3.2 del Estudio y el 8.3 de las Condiciones, en /terminos. */}
        {active ? (
          <div className="estudio-actions">
            {planState?.note ? null
              : <button type="button" className="estudio-primary" disabled={!canCreate} onClick={onCreate}>Crear</button>}
            <button type="button" className="estudio-secondary" onClick={onChange}>Cambiar</button>
          </div>
        ) : null}
      </section>
    );
  }

  if (card.kind === 'creating') {
    const pct = card.progress && card.progress.total > 0 ? Math.round((card.progress.current / card.progress.total) * 100) : 0;
    return (
      <section className="estudio-card" aria-label={`Creando: ${card.title}`} aria-live="polite">
        <p className="estudio-creating-head"><Icon name="loader" size={16} className="estudio-spin" />
          {creatingLabel(card)}{card.progress ? ` · escena ${card.progress.current} de ${card.progress.total}` : ''}</p>
        <div className="estudio-items">
          {card.items?.map(item => (
            <div key={item.index} className="estudio-item">
              <ItemThumb item={item} />
              <div className="estudio-item-main"><strong>{item.index} · {item.title}</strong>{item.subtitle ? <span>{item.subtitle}</span> : null}</div>
              <StateMark state={item.state} />
            </div>
          ))}
        </div>
        <div className="estudio-progress" role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100}><div style={{ width: `${pct}%` }} /></div>
        <p className="estudio-foot">Unos minutos. Puedes seguir trabajando; te aviso al terminar.</p>
      </section>
    );
  }

  if (card.kind === 'images') {
    return (
      <section className="estudio-card" aria-label={card.title}>
        <p className="estudio-eyebrow">{card.title}</p>
        <div className="estudio-images">
          {card.images?.map(image => (
            <div key={image.id} className={clsx('estudio-image', image.selected && 'is-selected')}>
              <div className="estudio-image-frame">{image.previewUrl ? <img src={image.previewUrl} alt={image.label} /> : <Icon name="image" size={30} />}</div>
              <div className="estudio-image-foot">
                <strong>{image.label}</strong>
                {active ? <button type="button" className="estudio-link" onClick={openViewer}><Icon name="maximize-2" size={13} /> Ver en grande</button> : null}
              </div>
            </div>
          ))}
        </div>
        {card.imageMeta ? <p className="estudio-meta">{metaLine(card)}</p> : null}
        {viewer ? <EstudioViewer card={card} onClose={() => setViewer(false)} /> : null}
      </section>
    );
  }

  if (card.kind === 'publish') {
    return (
      <section className="estudio-card estudio-publish" aria-label={`Para publicar: ${card.title}`}>
        <p className="estudio-eyebrow">Para publicar</p>
        <div className="estudio-publish-row">
          <span className="estudio-publish-icon" aria-hidden="true"><Icon name="image" size={20} /></span>
          <div className="estudio-publish-main"><strong>{card.title}</strong>{card.publishTarget ? <span>{card.publishTarget.detail}</span> : null}</div>
        </div>
        {active ? (
          <div className="estudio-actions">
            <button type="button" className="estudio-primary" onClick={onPublish ?? (() => sendPrompt('Sí, publícala.'))}>Publicar</button>
            <button type="button" className="estudio-secondary" onClick={onChange}>Cancelar</button>
            <span className="estudio-hint">o contesta «sí»</span>
          </div>
        ) : null}
      </section>
    );
  }

  // result
  const first = card.items?.[0];
  // El vídeo se reproduce INLINE en la propia tarjeta (principio: minimizar lo que saca al cliente de la conversación).
  // Solo hay reproductor cuando la entrega al Drive confirmó un fileId (cierre honesto); si no, no se llega a esta tarjeta.
  const canPlay = typeof card.previewFileId === 'string' && card.previewFileId.length > 0;
  const playInline = () => { if (canPlay) setPlaying(true); };
  // Descargar: si el backend manda un downloadUrl real (signed URL de GCS), descarga directa 1-clic. Mientras no,
  // APAÑO: abrir la VISTA del archivo en Drive (no el enlace `uc?export=download`, que fuerza authuser=0 y da 403 si
  // el clip vive en el Drive de otra cuenta). Desde la vista de Drive el cliente descarga con su cuenta correcta.
  const downloadHref = card.downloadUrl ?? (canPlay ? driveFileViewUrl(card.previewFileId as string) : undefined);
  // 11-12-2026 (dueño): la pieza se ve directamente desde su Google Cloud (sin esperar a Drive).
  const media = cardMedia;
  return (
    <section className="estudio-card" aria-label={`Resultado: ${card.title}`}>
      <div className="estudio-player">
        {media && viewer ? (
          // Con el visor ampliado abierto no hay un segundo reproductor en la tarjeta (el dueño lo leía como «dos vídeos»).
          <span className="estudio-player-title">{card.title}</span>
        ) : media ? (
          card.mediaKind === 'image' ? <img className="estudio-media" src={media} alt={card.title} />
            : card.mediaKind === 'audio' ? <audio className="estudio-media-audio" src={media} controls preload="metadata" aria-label={card.title} />
              : <video className="estudio-media" src={media} controls playsInline preload="metadata" aria-label={card.title} />
        ) : playing && canPlay && !viewer ? (
          // Reproducción INLINE: el MISMO embed nativo de Drive del visor, dentro de la tarjeta. No abre modal.
          // Al abrir el visor ampliado (`viewer`) se desmonta este iframe: nunca dos reproductores de Drive a la vez
          // (el dueño confundía el reproductor del modal + este de fondo con «dos vídeos / dos cobros»).
          <iframe className="estudio-viewer-drive" src={drivePreviewUrl(card.previewFileId as string)} title={card.title} allow="autoplay" />
        ) : (
          <button type="button" className="estudio-player-trigger" onClick={playInline} disabled={!canPlay} aria-label={isImage(card) ? 'Ver la imagen aquí' : isAudio(card) ? 'Escuchar el audio aquí' : 'Reproducir el vídeo aquí'}>
            {first?.posterUrl ? <img src={first.posterUrl} alt="" /> : null}
            <span className="estudio-player-play"><Icon name="play" size={22} /></span>
            <span className="estudio-player-title">{card.title}</span>
          </button>
        )}
        {/* Expandir: ÚNICA acción que abre el visor ampliado (modal). Separado del play (play NUNCA abre modal). */}
        <button type="button" className="estudio-player-expand" onClick={openViewer} aria-label="Ver en grande (vista ampliada)"><Icon name="maximize-2" size={16} /></button>
      </div>
      {/* Tira de escenas SOLO con varias escenas (sirve para elegir entre ellas). Con un único clip la tira sería un
          recuadro redundante bajo el reproductor que el dueño lee como «un segundo vídeo»: en ese caso no se muestra.
          La miniatura es SIEMPRE una imagen/ícono ligero, nunca un reproductor completo de Drive. */}
      {(card.items?.length ?? 0) > 1 ? (
        <div className="estudio-strip">
          {card.items?.map(item => (
            <button key={item.index} type="button" className="estudio-strip-item" onClick={playInline}>
              <span className="estudio-thumb is-ready">{item.posterUrl ? <img src={item.posterUrl} alt="" /> : <Icon name="play" size={16} />}</span>
              <span className="estudio-strip-label">{item.index} · {item.title}{item.durationSec ? ` · ${item.durationSec} s` : ''}</span>
            </button>
          ))}
        </div>
      ) : null}
      {card.meta ? <p className="estudio-meta">{card.version ? `Versión ${card.version} · ` : ''}{metaLine(card)}</p> : null}
      {resultState?.note && !media ? <p className="estudio-foot">{resultState.note}</p> : null}
      {media && resultState?.driveMessage ? <p className="estudio-foot" role="status">{resultState.driveMessage}</p> : null}
      {active ? (
        <div className="estudio-actions">
          {resultState?.publish === false ? null
            : <button type="button" className="estudio-primary" onClick={onPublish ?? (() => sendPrompt('Sí, publícalo.'))}>Publicar</button>}
          {media && downloadHref ? (
            <a className="estudio-secondary" href={downloadHref} download><Icon name="download" size={14} /> Descargar</a>
          ) : (
            <button type="button" className="estudio-secondary" disabled={!downloadHref} onClick={() => { if (downloadHref) window.open(downloadHref, '_blank', 'noopener'); }}><Icon name="download" size={14} /> Descargar</button>
          )}
          {media ? (canPlay ? (
            <a className="estudio-secondary" href={driveFileViewUrl(card.previewFileId as string)} target="_blank" rel="noopener noreferrer"><Icon name="check" size={14} /> Ver en Drive</a>
          ) : resultState?.onSaveDrive ? (
            <button type="button" className="estudio-secondary" disabled={resultState.driveSaving} onClick={resultState.onSaveDrive}><Icon name="upload-cloud" size={14} /> {resultState.driveSaving ? 'Guardando en Drive…' : 'Guardar en Drive'}</button>
          ) : null) : null}
          {card.cloudFolderUrl ? (
            <a className="estudio-secondary" href={card.cloudFolderUrl} target="_blank" rel="noopener noreferrer"><Icon name="external-link" size={14} /> Abrir carpeta en Cloud</a>
          ) : null}
          {resultState?.change === false ? null
            : <button type="button" className="estudio-secondary" onClick={onChange}><Icon name="refresh-cw" size={14} /> Cambiar una escena</button>}
          {/* «Abrir en Estudio» RETIRADO (29-10, decisión del dueño): el Estudio vive en el chat (no hay vista de módulo
              ni deep-link de la pieza), así que no tiene destino; y el modal ampliado debe abrirse SOLO con el botón ⤢.
              Reactivar como navegación al módulo Estudio cuando exista una vista de la pieza. */}
        </div>
      ) : null}
      {viewer ? <EstudioViewer card={card} publish={resultState?.publish !== false} onClose={() => setViewer(false)} /> : null}
    </section>
  );
}
