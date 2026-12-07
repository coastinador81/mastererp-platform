import { useState } from 'react';
import clsx from 'clsx';
import { Dialog } from '@/shared/ui';
import {
  ESTUDIO_ELEMENT_LABELS, ESTUDIO_ELEMENT_MAX_PHOTOS, estudioElementThumbUrl, estudioPhotoCount, httpEstudioElementsClient,
  type EstudioElement, type EstudioElementsClient, type EstudioPhotoProblem,
} from '../../api/estudioElements';
import { useEstudioElementPhoto } from '../../hooks/estudioElementPhoto';

/** Por qué no se ve una foto, en llano. Conectar Google Cloud es un paso pendiente, no un fallo. */
export const ESTUDIO_PHOTO_NOTES: Record<EstudioPhotoProblem, string> = {
  cloud: 'Conecta tu Google Cloud para ver tus fotos. Pídeselo a Uony aquí al lado.',
  pilot: 'Las fotos de tus elementos aún no están disponibles para tu cuenta.',
  missing: 'Esta foto ya no está disponible.',
  unavailable: 'No se ha podido cargar la foto.',
};

/** Miniatura de la tira; si no se puede ver, queda el número de la foto. */
function StripPhoto({ elementId, index }: { elementId: string; index: number }) {
  const [failed, setFailed] = useState(false);
  if (failed) return <span aria-hidden="true">{index + 1}</span>;
  return <img src={estudioElementThumbUrl(elementId, index)} alt="" draggable={false} onError={() => setFailed(true)} />;
}

/**
 * Ficha de un elemento, solo para verlo: su nombre, su tipo y sus fotos (de 1 a 3), una grande cada vez. No edita ni
 * borra, así que no lleva pie: se cierra con la X, con Escape o fuera. Se monta al abrirse y se desmonta al cerrarse:
 * al cerrar no queda ninguna foto en memoria.
 */
export function EstudioElementViewer({ element, client = httpEstudioElementsClient, onClose }: {
  element: EstudioElement;
  client?: EstudioElementsClient;
  onClose: () => void;
}) {
  const count = Math.min(element.photoCount, ESTUDIO_ELEMENT_MAX_PHOTOS);
  const [position, setPosition] = useState(0);
  const photo = useEstudioElementPhoto(client, element.id, count > 0 ? position : null);
  const failed = photo.status === 'missing' || photo.status === 'unavailable';

  let shown;
  if (photo.status === 'ready') shown = <img src={photo.url} alt={`Foto ${position + 1} de ${element.name}`} />;
  else if (photo.status === 'loading') shown = <p role="status">Cargando la foto…</p>;
  else {
    shown = (
      <div className="estudio-element-photo-note" role={failed ? 'alert' : 'status'}>
        <p>{ESTUDIO_PHOTO_NOTES[photo.status]}</p>
        {photo.status === 'unavailable' ? <button type="button" className="estudio-secondary" onClick={photo.retry}>Reintentar</button> : null}
      </div>
    );
  }

  return (
    <Dialog open onClose={onClose} title={element.name} size="lg" className="estudio-element-viewer"
      description={`${ESTUDIO_ELEMENT_LABELS[element.type].one} · ${estudioPhotoCount(element.photoCount)}`}>
      {count > 0 ? <div className="estudio-element-photo">{shown}</div> : null}
      {count > 1 ? (
        <ul className="estudio-element-strip" aria-label={`Fotos de ${element.name}`}>
          {Array.from({ length: count }, (_, index) => (
            <li key={index}>
              <button type="button" className={clsx(index === position && 'is-selected')} aria-pressed={index === position}
                aria-label={`Foto ${index + 1}`} onClick={() => setPosition(index)}>
                <StripPhoto elementId={element.id} index={index} />
              </button>
            </li>
          ))}
        </ul>
      ) : null}
    </Dialog>
  );
}
