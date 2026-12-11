import { useCallback, useEffect, useMemo, useState } from 'react';
import { USE_MOCKS } from '@/shared/api/config';
import { useSession } from '@/modules/auth';
import { deleteEstudioPiece, hiddenEstudioPieces, type EstudioClipClient } from '../../api/estudioClip';
import { newConversation, setChatPanel } from '../../hooks/actions';
import type { EstudioElementsState } from '../../hooks/estudioElements';
import { useWorkspaceStore } from '../../hooks/workspaceStore';
import { estudioLibraryEntries, estudioMatches, inEstudioLibrary, type EstudioLibraryEntry } from '../../model/estudioLibrary';
import { EstudioElementsCard } from './EstudioElementsCard';
import { EstudioLibraryItem, type EstudioClipView } from './EstudioLibraryItem';

/** «Nuevo proyecto»: conversación nueva con Uony en el panel del Estudio (hoja en móvil). */
export function askUonyInEstudio(): void {
  newConversation();
  setChatPanel(true);
}

export interface EstudioLibraryState {
  entries: EstudioLibraryEntry[];
  views: Record<string, EstudioClipView>;
  onState: (key: string, view: EstudioClipView) => void;
  created: EstudioLibraryEntry[];
  shown: EstudioLibraryEntry[];
  checking: boolean;
  query: string;
  setQuery: (query: string) => void;
  /** Borra la pieza (boceto v3): sale de la Biblioteca al momento y el servidor borra sus archivos. */
  remove: (entry: EstudioLibraryEntry) => Promise<void>;
}

/** Los vídeos de la Biblioteca: los ya pedidos a Uony, su estado (solo lectura) y la búsqueda por nombre. */
export function useEstudioLibrary(): EstudioLibraryState {
  const account = useSession().user?.email;
  const threads = useWorkspaceStore(state => state.threads);
  const historyLoading = useWorkspaceStore(state => state.historyLoading);
  const [hidden, setHidden] = useState<ReadonlySet<string>>(new Set());
  useEffect(() => {
    if (USE_MOCKS || !account) return;
    const ctrl = new AbortController();
    hiddenEstudioPieces(ctrl.signal).then(ids => setHidden(new Set(ids))).catch(() => undefined);
    return () => ctrl.abort();
  }, [account]);
  const entries = useMemo(() => (!USE_MOCKS && account
    ? estudioLibraryEntries(threads).filter(entry => !hidden.has(entry.quoteId)) : []), [threads, account, hidden]);
  const remove = useCallback(async (entry: EstudioLibraryEntry) => {
    await deleteEstudioPiece(entry.quoteId);
    setHidden(current => new Set([...current, entry.quoteId]));
  }, []);
  const [views, setViews] = useState<Record<string, EstudioClipView>>({});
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
  return { entries, views, onState, created, shown, checking, query, setQuery, remove };
}

/**
 * Columna Biblioteca del Estudio (boceto v3): «Nuevo proyecto», la búsqueda, la tarjeta «Elementos» (paso 4.1) y los
 * vídeos. La comparten la pantalla principal y la vista de Elementos.
 */
export function EstudioLibrary({ library, elements, client, selectedKey, elementsActive = false, onSelect, onNewElement }: {
  library: EstudioLibraryState;
  elements: EstudioElementsState;
  client?: EstudioClipClient;
  selectedKey?: string;
  elementsActive?: boolean;
  onSelect: (key: string) => void;
  onNewElement: () => void;
}) {
  const { entries, created, shown, checking, query, setQuery, onState } = library;
  const videos = created.length === 1 ? '1 vídeo' : `${created.length} vídeos`;
  const count = elements.elements.length
    ? `${videos} · ${elements.elements.length === 1 ? '1 elemento' : `${elements.elements.length} elementos`}` : videos;
  const visible = new Set(shown.map(entry => entry.key));
  return (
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
      <EstudioElementsCard state={elements} active={elementsActive} onNew={onNewElement} />
      <ul className="estudio-library-list">
        {entries.map(entry => (
          <EstudioLibraryItem key={entry.key} entry={entry} client={client} selected={entry.key === selectedKey}
            hidden={!visible.has(entry.key)} onSelect={onSelect} onState={onState} />
        ))}
      </ul>
      {checking && !created.length ? <p className="estudio-library-note" role="status">Buscando tus vídeos…</p> : null}
      {created.length && !shown.length ? <p className="estudio-library-note" role="status">Ningún vídeo se llama así.</p> : null}
    </aside>
  );
}
