import { useCallback, useMemo, useState } from 'react';
import { USE_MOCKS } from '@/shared/api/config';
import { useSession } from '@/modules/auth';
import type { EstudioClipClient } from '../../api/estudioClip';
import { newConversation, setChatPanel } from '../../hooks/actions';
import { useWorkspaceStore } from '../../hooks/workspaceStore';
import { estudioLibraryEntries, estudioMatches, inEstudioLibrary } from '../../model/estudioLibrary';
import { serviceIcon } from '../../model/services';
import { EstudioLibraryItem, type EstudioClipView } from './EstudioLibraryItem';
import { EstudioStage } from './EstudioStage';
import '../../styles/estudio-view.css';

/**
 * Pantalla del Estudio (/espacio/estudio), paso 1 del boceto v3 aprobado el 22-10-2026, orden del dueño del
 * 04-12-2026: a la izquierda la Biblioteca con los vídeos que el cliente ya ha pedido a Uony y, en el centro, el
 * vídeo elegido para verlo. La cabecera («Estudio» y «Volver al chat») y Uony a la derecha los pone el marco del
 * espacio, como en el resto de servicios. Solo lee: nada de esta pantalla crea ni cobra un vídeo; eso sigue siendo
 * el clic del cliente en «Crear» dentro de la conversación. Escenas, Elementos, Versiones y Publicar llegan en los
 * pasos siguientes, uno a uno; mientras, no se pintan botones que no harían nada.
 * Paso 2 (04-12-2026): «Nuevo proyecto» abre una conversación nueva con Uony aquí al lado, sin salir del Estudio, y
 * la búsqueda filtra la Biblioteca por nombre.
 */

/** «Nuevo proyecto»: conversación nueva con Uony en el panel del Estudio (hoja en móvil). */
export function askUonyInEstudio(): void {
  newConversation();
  setChatPanel(true);
}
export function EstudioView({ client }: { client?: EstudioClipClient }) {
  const account = useSession().user?.email;
  const threads = useWorkspaceStore(state => state.threads);
  const historyLoading = useWorkspaceStore(state => state.historyLoading);
  const entries = useMemo(() => (!USE_MOCKS && account ? estudioLibraryEntries(threads) : []), [threads, account]);
  const [views, setViews] = useState<Record<string, EstudioClipView>>({});
  const [chosen, setChosen] = useState<string | null>(null);
  const [query, setQuery] = useState('');

  const onState = useCallback((key: string, view: EstudioClipView) => {
    setViews(current => {
      const previous = current[key];
      if (previous && previous.phase === view.phase && previous.card === view.card && previous.message === view.message
        && previous.recheck === view.recheck) return current;
      return { ...current, [key]: view };
    });
  }, []);

  const created = entries.filter(entry => inEstudioLibrary(views[entry.key]?.phase));
  const shown = created.filter(entry => estudioMatches(entry.plan, query));
  const checking = historyLoading || entries.some(entry => !views[entry.key] || views[entry.key].phase === 'checking');
  // Al entrar se ve el vídeo terminado más reciente; después, el que elija el cliente.
  const selected = shown.find(entry => entry.key === chosen)
    ?? shown.find(entry => views[entry.key]?.phase === 'ready') ?? shown[0];
  const count = created.length === 1 ? '1 vídeo' : `${created.length} vídeos`;
  const visible = new Set(shown.map(entry => entry.key));

  return (
    <div className="estudio-view">
      <h1 className="sr-only">Estudio</h1>
      <aside className="estudio-library" aria-labelledby="estudio-library-title">
        <p className="module-eyebrow">{checking && !created.length ? 'Tus vídeos' : count}</p>
        <h2 id="estudio-library-title">Biblioteca</h2>
        <button type="button" className="estudio-secondary estudio-library-new" onClick={askUonyInEstudio}>
          <span aria-hidden="true">+</span> Nuevo proyecto
        </button>
        {created.length ? (
          <>
            <label className="sr-only" htmlFor="estudio-search">Buscar en la Biblioteca</label>
            <input id="estudio-search" className="estudio-library-search" type="search" placeholder="Buscar por nombre"
              value={query} onChange={event => setQuery(event.target.value)} />
          </>
        ) : null}
        <ul className="estudio-library-list">
          {entries.map(entry => (
            <EstudioLibraryItem key={entry.key} entry={entry} client={client} selected={entry.key === selected?.key}
              hidden={!visible.has(entry.key)} onSelect={setChosen} onState={onState} />
          ))}
        </ul>
        {checking && !created.length ? <p className="estudio-library-note" role="status">Buscando tus vídeos…</p> : null}
        {created.length && !shown.length ? <p className="estudio-library-note" role="status">Ningún vídeo se llama así.</p> : null}
      </aside>
      {selected ? <EstudioStage key={selected.key} entry={selected} view={views[selected.key]} /> : (
        <section className="module-empty" aria-labelledby="estudio-empty-title">
          <img src={serviceIcon('estudio')} alt="" />
          <h2 id="estudio-empty-title">{checking ? 'Buscando tus vídeos' : 'Aquí verás tus vídeos'}</h2>
          {checking ? null : <p>Pídele un vídeo a Uony aquí al lado; con contárselo por escrito basta.</p>}
          {checking ? null : (
            <div className="module-actions">
              <button type="button" className="primary-action" onClick={askUonyInEstudio}>Pedírselo a Uony</button>
            </div>
          )}
        </section>
      )}
    </div>
  );
}
