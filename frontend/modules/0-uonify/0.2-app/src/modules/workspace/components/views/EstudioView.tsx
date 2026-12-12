import { useEffect, useState } from 'react';
import { PanelLeftOpen } from 'lucide-react';
import { useLocation } from 'react-router';
import type { EstudioClipClient } from '../../api/estudioClip';
import { httpEstudioElementsClient, type EstudioElementsClient } from '../../api/estudioElements';
import { useEstudioElements } from '../../hooks/estudioElements';
import { prefetchEstudioMedia } from '../../model/estudioMediaCache';
import { serviceIcon } from '../../model/services';
import { EstudioElementDialog } from './EstudioElementDialog';
import type { EstudioNavigationState } from './EstudioElementsView';
import { EstudioLibrary, askUonyInEstudio, estudioEmptyTitle, useEstudioLibrary } from './EstudioLibrary';
import { EstudioStage } from './EstudioStage';
import '../../styles/estudio-view.css';
import '../../styles/estudio-elements.css';

export { askUonyInEstudio };

/**
 * Pantalla del Estudio (/espacio/estudio), paso 1 del boceto v3 aprobado el 22-10-2026, orden del dueño del
 * 04-12-2026: a la izquierda la Biblioteca con los vídeos que el cliente ya ha pedido a Uony y, en el centro, el
 * vídeo elegido para verlo. La cabecera («Estudio» y «Volver al chat») y Uony a la derecha los pone el marco del
 * espacio, como en el resto de servicios. Solo lee: nada de esta pantalla crea ni cobra un vídeo; eso sigue siendo
 * el clic del cliente en «Crear» dentro de la conversación. Escenas, Versiones y Publicar llegan en los pasos
 * siguientes, uno a uno; mientras, no se pintan botones que no harían nada.
 * Paso 2 (04-12-2026): «Nuevo proyecto» abre una conversación nueva con Uony aquí al lado, sin salir del Estudio, y
 * la búsqueda filtra la Biblioteca por nombre.
 * Paso 4.1 (05-12-2026): la tarjeta «Elementos» de la Biblioteca enseña hasta cuatro, lleva a su vista
 * (/espacio/estudio/elementos) y su «Nuevo» abre el diálogo para crear uno con fotos (sin coste).
 */
/** Cuántas piezas de la Biblioteca (las primeras) se bajan por adelantado. */
const PREFETCH_PIECES = 12;

export function EstudioView({ client, elementsClient = httpEstudioElementsClient }: {
  client?: EstudioClipClient;
  elementsClient?: EstudioElementsClient;
}) {
  const location = useLocation();
  const library = useEstudioLibrary();
  const elements = useEstudioElements(elementsClient);
  // Al volver desde Elementos con un vídeo elegido, se abre ese.
  const [chosen, setChosen] = useState<string | null>((location.state as EstudioNavigationState | null)?.estudioVideo ?? null);
  const [creating, setCreating] = useState(false);
  // X de la pieza (boceto v3): el centro queda libre hasta que el cliente elija otra.
  const [closed, setClosed] = useState(false);
  // Icono de panel (boceto v3): la Biblioteca se oculta y la pieza ocupa el ancho; el mismo icono la devuelve.
  const [libraryHidden, setLibraryHidden] = useState(false);
  const { shown, created, views, checking, filter, query } = library;
  const filteredOut = created.length > 0 && shown.length === 0;

  // Al entrar se ve el vídeo terminado más reciente; después, el que elija el cliente.
  const selected = closed ? undefined : shown.find(entry => entry.key === chosen)
    ?? shown.find(entry => views[entry.key]?.phase === 'ready') ?? shown[0];
  const choose = (key: string) => { setClosed(false); setChosen(key); };

  // Pasar de pieza a pieza al instante (12-12-2026): las piezas listas se bajan en segundo plano, la elegida primero.
  const selectedMedia = selected ? views[selected.key]?.card?.mediaUrl : undefined;
  const readyMedia = shown.slice(0, PREFETCH_PIECES).map(entry => views[entry.key])
    .map(view => (view?.phase === 'ready' ? view.card?.mediaUrl : undefined)).filter(Boolean).join('\n');
  useEffect(() => {
    prefetchEstudioMedia([selectedMedia, ...readyMedia.split('\n')]);
  }, [selectedMedia, readyMedia]);

  return (
    <div className="estudio-view">
      <h1 className="sr-only">Estudio</h1>
      {libraryHidden ? (
        <aside className="estudio-library is-collapsed" aria-label="Biblioteca oculta">
          <button type="button" className="estudio-icon-button" aria-label="Mostrar la Biblioteca" title="Mostrar la Biblioteca"
            onClick={() => setLibraryHidden(false)}>
            <PanelLeftOpen size={17} strokeWidth={1.8} aria-hidden="true" />
          </button>
        </aside>
      ) : (
        <EstudioLibrary library={library} elements={elements} client={client} selectedKey={selected?.key}
          onSelect={choose} onNewElement={() => setCreating(true)} onCollapse={() => setLibraryHidden(true)} />
      )}
      {selected ? (
        <EstudioStage key={selected.key} entry={selected} view={views[selected.key]}
          onDelete={async () => { await library.remove(selected); setChosen(null); }} onClose={() => setClosed(true)} />
      ) : filteredOut ? (
        <section className="module-empty" aria-labelledby="estudio-filtered-title">
          <img src={serviceIcon('estudio')} alt="" />
          <h2 id="estudio-filtered-title">{estudioEmptyTitle(filter, query)}</h2>
          <p>{query.trim() ? 'Prueba con otro nombre o con el de tu producto.' : 'Pídesela a Uony aquí al lado; con contárselo por escrito basta.'}</p>
          {query.trim() ? null : (
            <div className="module-actions">
              <button type="button" className="primary-action" onClick={askUonyInEstudio}>Pedírselo a Uony</button>
            </div>
          )}
        </section>
      ) : closed && shown.length ? (
        <section className="module-empty" aria-labelledby="estudio-closed-title">
          <img src={serviceIcon('estudio')} alt="" />
          <h2 id="estudio-closed-title">Elige una pieza de tu Biblioteca</h2>
          <p>O pídele una nueva a Uony aquí al lado.</p>
        </section>
      ) : (
        <section className="module-empty" aria-labelledby="estudio-empty-title">
          <img src={serviceIcon('estudio')} alt="" />
          <h2 id="estudio-empty-title">{checking ? 'Buscando tus piezas' : 'Aquí verás tus piezas'}</h2>
          {checking ? null : <p>Pídele a Uony un vídeo, una imagen, una voz en off o música aquí al lado; con contárselo por escrito basta.</p>}
          {checking ? null : (
            <div className="module-actions">
              <button type="button" className="primary-action" onClick={askUonyInEstudio}>Pedírselo a Uony</button>
            </div>
          )}
        </section>
      )}
      {creating ? (
        <EstudioElementDialog client={elementsClient} onClose={() => setCreating(false)}
          onCreated={() => { setCreating(false); elements.reload(); }} />
      ) : null}
    </div>
  );
}
