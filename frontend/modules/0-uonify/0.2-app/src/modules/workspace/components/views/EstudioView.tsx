import { useEffect, useState } from 'react';
import { useLocation } from 'react-router';
import type { EstudioClipClient } from '../../api/estudioClip';
import { httpEstudioElementsClient, type EstudioElementsClient } from '../../api/estudioElements';
import { followEstudioThread } from '../../hooks/actions';
import { useEstudioElements } from '../../hooks/estudioElements';
import { prefetchEstudioMedia } from '../../model/estudioMediaCache';
import { serviceIcon } from '../../model/services';
import { EstudioElementDialog } from './EstudioElementDialog';
import type { EstudioNavigationState } from './EstudioElementsView';
import { askUonyInEstudio, estudioEmptyTitle, estudioProjectKey, useEstudioLibrary } from './EstudioLibrary';
import { EstudioProjectStage, type EstudioReadyPiece } from './EstudioProject';
import { estudioPieceKind } from '../../model/estudioLibrary';
import { EstudioLibraryPane } from './EstudioLibraryPane';
import { EstudioStage } from './EstudioStage';
import '../../styles/estudio-view.css';
import '../../styles/estudio-elements.css';
import '../../styles/estudio-responsive.css';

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
const PICK_KEY = 'uonify.estudio.pick';

function rememberedEstudioPick(): string | null {
  try { return window.sessionStorage.getItem(PICK_KEY); } catch { return null; }
}

function rememberEstudioPick(key: string) {
  try { window.sessionStorage.setItem(PICK_KEY, key); } catch { /* sin almacenamiento: se abre la más reciente */ }
}

export function EstudioView({ client, elementsClient = httpEstudioElementsClient }: {
  client?: EstudioClipClient;
  elementsClient?: EstudioElementsClient;
}) {
  const location = useLocation();
  const library = useEstudioLibrary();
  const elements = useEstudioElements(elementsClient);
  // Al volver desde Elementos con un vídeo elegido, se abre ese.
  // 17-12-2026: y si se fue a Elementos (u otra pantalla) y vuelve, sigue en la pieza o el proyecto que tenía abierto.
  const [chosen, setChosen] = useState<string | null>(
    (location.state as EstudioNavigationState | null)?.estudioVideo ?? rememberedEstudioPick());
  const [creating, setCreating] = useState(false);
  // X de la pieza (boceto v3): el centro queda libre hasta que el cliente elija otra.
  const [closed, setClosed] = useState(false);
  // Icono de panel (boceto v3): la Biblioteca se oculta y la pieza ocupa el ancho; el mismo icono la devuelve.
  const { shown, created, views, checking, filter, query } = library;
  const filteredOut = created.length > 0 && shown.length === 0;

  // Proyectos (pasos 6 y 7): la selección puede ser un proyecto en vez de una pieza.
  const project = closed ? undefined : library.projects.find(p => estudioProjectKey(p.id) === chosen);
  const readyPieces: EstudioReadyPiece[] = library.created
    .filter(entry => views[entry.key]?.phase === 'ready')
    .map(entry => ({ quoteId: entry.quoteId, title: entry.plan.title, kind: estudioPieceKind(entry.plan, views[entry.key]?.card) }));
  // Al entrar se ve el vídeo terminado más reciente; después, el que elija el cliente.
  const selected = closed || project ? undefined : shown.find(entry => entry.key === chosen)
    ?? shown.find(entry => views[entry.key]?.phase === 'ready') ?? shown[0];
  const choose = (key: string) => {
    setClosed(false); setChosen(key); rememberEstudioPick(key);
    // 17-12-2026 (pruebas del dueño): el chat de la derecha pasa a la conversación de la pieza o del proyecto elegido.
    const pick = library.projects.find(p => estudioProjectKey(p.id) === key)?.threadId
      ?? library.entries.find(entry => entry.key === key)?.chatThreadId;
    if (pick) followEstudioThread(pick);
    // 14-12: en pantalla estrecha la pieza va arriba y la Biblioteca debajo; al tocar una, se sube a verla.
    if (window.matchMedia?.('(max-width: 760px)').matches) {
      requestAnimationFrame(() => document.querySelector('.estudio-view > .estudio-stage')?.scrollIntoView?.({ block: 'start', behavior: 'smooth' }));
    }
  };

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
      <EstudioLibraryPane library={library} elements={elements} client={client}
        onSelect={choose} onNewElement={() => setCreating(true)} selectedKey={project ? estudioProjectKey(project.id) : selected?.key} />
      {project ? (
        <EstudioProjectStage key={project.id} projectId={project.id} pieces={readyPieces}
          version={`${project.updatedAt}|${project.state}|${project.progress.done}|${readyPieces.length}`}
          onClose={() => { setClosed(true); library.reloadProjects(); }} onChanged={library.reloadProjects} />
      ) : selected ? (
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
