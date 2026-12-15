import { useEffect, useRef, useState } from 'react';
import clsx from 'clsx';
import { Dialog } from '@/shared/ui';
import {
  ESTUDIO_ELEMENT_LABELS, ESTUDIO_ELEMENT_MAX_PHOTOS, ESTUDIO_ELEMENT_NAME_MAX, ESTUDIO_ELEMENT_TYPES, estudioElementServerError,
  estudioElementThumbUrl, estudioPhotoCount, httpEstudioElementsClient, ESTUDIO_VOICES,
  type EstudioElement, type EstudioElementType, type EstudioElementsClient, type EstudioPhotoProblem, type EstudioVoice,
} from '../../api/estudioElements';
import { useEstudioElementPhoto } from '../../hooks/estudioElementPhoto';
import type { GoogleCloudReturn } from '../../hooks/googleCloudReturn';

/** Por qué no se ve una foto, en llano. */
export const ESTUDIO_PHOTO_NOTES: Record<Exclude<EstudioPhotoProblem, 'cloud'>, string> = {
  pilot: 'Las fotos de tus elementos aún no están disponibles para tu cuenta.',
  missing: 'Esta foto ya no está disponible.',
  unavailable: 'No se ha podido cargar la foto.',
};
/**
 * Google Cloud es un paso pendiente, no un fallo. Las fotos ya estuvieron en el Google Cloud del cliente, así que lo
 * normal es «volver a conectar»; «conectar» solo cuando consta que hoy no hay ninguna conexión.
 */
export const ESTUDIO_PHOTO_CLOUD = {
  again: { note: 'Vuelve a conectar tu Google Cloud para ver tus fotos.', action: 'Volver a conectar Google Cloud' },
  first: { note: 'Conecta tu Google Cloud para ver tus fotos.', action: 'Conectar Google Cloud' },
} as const;
const NO_CLOUD: GoogleCloudReturn = { returns: 0, disconnected: false };

/** Miniatura de la tira; si no se puede ver, queda el número de la foto hasta que Google vuelva a estar listo. */
function StripPhoto({ elementId, index, cloudReturns }: { elementId: string; index: number; cloudReturns: number }) {
  const [failedAt, setFailedAt] = useState<number | null>(null);
  if (failedAt === cloudReturns) return <span aria-hidden="true">{index + 1}</span>;
  return <img src={estudioElementThumbUrl(elementId, index)} alt="" draggable={false} onError={() => setFailedAt(cloudReturns)} />;
}

/**
 * Ficha de un elemento: su nombre, su tipo y sus fotos (de 1 a 3), una grande cada vez. Boceto v3 (11-12-2026): su pie
 * permite editar el nombre y el tipo, y borrarlo tras confirmarlo. Se cierra con la X, con Escape o fuera. Se monta al abrirse y se desmonta al cerrarse:
 * al cerrar no queda ninguna foto en memoria. Si falta Google Cloud, `onConnect` cierra la ficha y lleva a la tarjeta
 * de Google de la conversación (con la ficha abierta, la conversación no se puede usar).
 */
export function EstudioElementViewer({ element, client = httpEstudioElementsClient, cloud = NO_CLOUD, onConnect, onClose, onChanged }: {
  element: EstudioElement;
  client?: EstudioElementsClient;
  cloud?: GoogleCloudReturn;
  onConnect?: () => void;
  onClose: () => void;
  /** Tras editar o borrar: la lista se vuelve a leer. */
  onChanged?: () => void;
}) {
  const [mode, setMode] = useState<'view' | 'edit' | 'delete'>('view');
  const [name, setName] = useState(element.name);
  const [type, setType] = useState<EstudioElementType>(element.type);
  const [voice, setVoice] = useState<EstudioVoice | null>(element.voice ?? null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const canEdit = !!client.update;
  const canDelete = !!client.remove;
  const save = () => {
    const clean = name.trim();
    if (!clean) { setError('Escribe un nombre.'); return; }
    if (!client.update) return;
    setBusy(true); setError(null);
    client.update(element.id, type === 'character' ? { name: clean, type, voice } : { name: clean, type })
      .then(() => { setBusy(false); setMode('view'); onChanged?.(); })
      .catch(failure => { setBusy(false); setError(estudioElementServerError(failure).message); });
  };
  const remove = () => {
    if (!client.remove) return;
    setBusy(true); setError(null);
    client.remove(element.id)
      .then(() => { onChanged?.(); onClose(); })
      .catch(failure => { setBusy(false); setError(estudioElementServerError(failure).message); });
  };
  const footer = !canEdit && !canDelete ? undefined : mode === 'edit' ? (
    <div className="estudio-element-footer">
      {error ? <p className="estudio-element-footer-error" role="alert">{error}</p> : null}
      <div className="estudio-element-footer-end">
        <button type="button" className="estudio-secondary" onClick={() => { setMode('view'); setName(element.name); setType(element.type); setVoice(element.voice ?? null); setError(null); }} disabled={busy}>Cancelar</button>
        <button type="button" className="primary-action" onClick={save} disabled={busy}>{busy ? 'Guardando…' : 'Guardar cambios'}</button>
      </div>
    </div>
  ) : mode === 'delete' ? (
    <div className="estudio-element-footer">
      <p className="estudio-element-footer-note"><strong>¿Borrar «{element.name}»?</strong> Las piezas que ya creaste con él no cambian.</p>
      {error ? <p className="estudio-element-footer-error" role="alert">{error}</p> : null}
      <div className="estudio-element-footer-end">
        <button type="button" className="estudio-secondary" onClick={() => { setMode('view'); setError(null); }} disabled={busy}>Cancelar</button>
        <button type="button" className="estudio-danger" onClick={remove} disabled={busy}>{busy ? 'Borrando…' : 'Borrar'}</button>
      </div>
    </div>
  ) : (
    <div className="estudio-element-footer">
      {canDelete ? <button type="button" className="estudio-secondary" onClick={() => setMode('delete')}>Borrar</button> : null}
      {canEdit ? <div className="estudio-element-footer-end"><button type="button" className="estudio-secondary" onClick={() => setMode('edit')}>Editar</button></div> : null}
    </div>
  );
  const count = Math.min(element.photoCount, ESTUDIO_ELEMENT_MAX_PHOTOS);
  const [position, setPosition] = useState(0);
  const photo = useEstudioElementPhoto(client, element.id, count > 0 ? position : null, cloud.returns);
  const failed = photo.status === 'missing' || photo.status === 'unavailable';
  const zone = useRef<HTMLDivElement>(null);
  const action = useRef<HTMLButtonElement>(null);
  // «Reintentar» desaparece al pulsarlo: el foco espera en la zona de la foto y, si vuelve a haber un botón, pasa a él.
  const waiting = useRef(false);
  useEffect(() => {
    if (photo.status === 'loading' || !waiting.current) return;
    waiting.current = false;
    if (document.activeElement === zone.current) action.current?.focus();
  }, [photo.status]);
  const retry = () => { waiting.current = true; zone.current?.focus(); photo.retry(); };

  let shown;
  if (photo.status === 'ready') shown = <img src={photo.url} alt={`Foto ${position + 1} de ${element.name}`} />;
  else if (photo.status === 'loading') shown = <p role="status">Cargando la foto…</p>;
  else {
    const cloudText = ESTUDIO_PHOTO_CLOUD[cloud.disconnected ? 'first' : 'again'];
    shown = (
      <div className="estudio-element-photo-note" role={failed ? 'alert' : 'status'}>
        <p>{photo.status === 'cloud' ? cloudText.note : ESTUDIO_PHOTO_NOTES[photo.status]}</p>
        {photo.status === 'unavailable' ? <button ref={action} type="button" className="estudio-secondary" onClick={retry}>Reintentar</button> : null}
        {photo.status === 'cloud' && onConnect ? <button ref={action} type="button" className="estudio-secondary" onClick={onConnect}>{cloudText.action}</button> : null}
      </div>
    );
  }

  return (
    <Dialog open onClose={onClose} title={element.name} size="lg" className="estudio-element-viewer" footer={footer}
      description={[ESTUDIO_ELEMENT_LABELS[element.type].one, estudioPhotoCount(element.photoCount),
        element.voice ? ESTUDIO_VOICES[element.voice] : null].filter(Boolean).join(' · ')}>
      {mode === 'edit' ? (
        <div className="estudio-element-edit">
          <label>Nombre
            <input value={name} maxLength={ESTUDIO_ELEMENT_NAME_MAX} onChange={event => setName(event.target.value)} />
          </label>
          <div className="estudio-element-types" role="group" aria-label="Tipo">
            {ESTUDIO_ELEMENT_TYPES.map(option => (
              <button key={option} type="button" aria-pressed={option === type} onClick={() => setType(option)}>
                {ESTUDIO_ELEMENT_LABELS[option].one}
              </button>
            ))}
          </div>
          {type === 'character' ? (
            <label>Voz
              <select value={voice ?? ''} onChange={event => setVoice((event.target.value || null) as EstudioVoice | null)}>
                <option value="">Sin voz</option>
                {(Object.keys(ESTUDIO_VOICES) as EstudioVoice[]).map(option => (
                  <option key={option} value={option}>{ESTUDIO_VOICES[option]}</option>
                ))}
              </select>
            </label>
          ) : null}
        </div>
      ) : null}
      {count > 0 ? <div className="estudio-element-photo" ref={zone} tabIndex={-1}>{shown}</div> : null}
      {count > 1 ? (
        <ul className="estudio-element-strip" aria-label={`Fotos de ${element.name}`}>
          {Array.from({ length: count }, (_, index) => (
            <li key={index}>
              <button type="button" className={clsx(index === position && 'is-selected')} aria-pressed={index === position}
                aria-label={`Foto ${index + 1}`} onClick={() => setPosition(index)}>
                <StripPhoto elementId={element.id} index={index} cloudReturns={cloud.returns} />
              </button>
            </li>
          ))}
        </ul>
      ) : null}
    </Dialog>
  );
}
