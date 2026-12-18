import { useCallback, useEffect, useMemo, useState } from 'react';
import clsx from 'clsx';
import { USE_MOCKS } from '@/shared/api/config';
import { ArrowLeft, Layers, MessageSquare, PanelLeftClose, Plus, Search, Upload } from 'lucide-react';
import { useSession } from '@/modules/auth';
import { deleteEstudioPiece, hiddenEstudioPieces, type EstudioClipClient } from '../../api/estudioClip';
import { estudioProjectDetail, listEstudioProjects, type EstudioProjectHeader } from '../../api/estudioProjects';
import { newConversation, setChatPanel } from '../../hooks/actions';
import type { EstudioElementsState } from '../../hooks/estudioElements';
import { useEstudioProjectsRefresh } from '../../hooks/estudioProjectsRefresh';
import { useWorkspaceStore } from '../../hooks/workspaceStore';
import {
  ESTUDIO_LIBRARY_FILTERS, estudioFilterMatches, estudioLibraryEntries, estudioMatches, estudioPieceKind, inEstudioLibrary,
  type EstudioLibraryEntry, type EstudioLibraryFilter,
} from '../../model/estudioLibrary';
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
  filter: EstudioLibraryFilter;
  setFilter: (filter: EstudioLibraryFilter) => void;
  /** Borra la pieza (boceto v3): sale de la Biblioteca al momento y el servidor borra sus archivos. */
  remove: (entry: EstudioLibraryEntry) => Promise<void>;
  /** Proyectos con escenas (pasos 6 y 7), los más recientes primero. */
  projects: EstudioProjectHeader[];
  reloadProjects: () => void;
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
  const [projects, setProjects] = useState<EstudioProjectHeader[]>([]);
  const [projectsRead, setProjectsRead] = useState(0);
  const reloadProjects = useCallback(() => setProjectsRead(n => n + 1), []);
  useEffect(() => {
    if (USE_MOCKS || !account) return;
    const ctrl = new AbortController();
    listEstudioProjects(ctrl.signal).then(setProjects).catch(() => undefined);
    return () => ctrl.abort();
  }, [account, projectsRead]);
  const [views, setViews] = useState<Record<string, EstudioClipView>>({});
  const [query, setQuery] = useState('');
  const [filter, setFilter] = useState<EstudioLibraryFilter>('all');

  const onState = useCallback((key: string, view: EstudioClipView) => {
    setViews(current => {
      const previous = current[key];
      if (previous && previous.phase === view.phase && previous.card === view.card && previous.message === view.message
        && previous.recheck === view.recheck) return current;
      return { ...current, [key]: view };
    });
  }, []);

  const messages = useMemo(() => threads.reduce((n, thread) => n + thread.messages.length, 0), [threads]);
  const phases = entries.map(entry => views[entry.key]?.phase ?? '').join(',');
  useEstudioProjectsRefresh(reloadProjects, messages, phases);

  const created = entries.filter(entry => inEstudioLibrary(views[entry.key]?.phase));
  const shown = created.filter(entry => estudioMatches(entry.plan, query)
    && estudioFilterMatches(estudioPieceKind(entry.plan, views[entry.key]?.card), filter));
  const checking = historyLoading || entries.some(entry => !views[entry.key] || views[entry.key].phase === 'checking');
  return { entries, views, onState, created, shown, checking, query, setQuery, filter, setFilter, remove, projects, reloadProjects };
}

/**
 * Columna Biblioteca del Estudio (boceto v3): «Nuevo proyecto», la búsqueda, la tarjeta «Elementos» (paso 4.1) y los
 * vídeos. La comparten la pantalla principal y la vista de Elementos.
 */
export function EstudioLibrary({ library, elements, client, selectedKey, elementsActive = false, onSelect, onNewElement, onCollapse, onBack }: {
  library: EstudioLibraryState;
  elements: EstudioElementsState;
  client?: EstudioClipClient;
  selectedKey?: string;
  elementsActive?: boolean;
  onSelect: (key: string) => void;
  onNewElement: () => void;
  /** Icono de panel junto al título (boceto v3): oculta la Biblioteca para dar todo el ancho a la pieza. */
  onCollapse?: () => void;
  /** 17-12-2026: dentro de Elementos, flecha junto a «Biblioteca» para volver a donde estaba. */
  onBack?: () => void;
}) {
  const { entries, created, shown, checking, query, setQuery, filter, setFilter, onState, projects } = library;
  const pieces = created.length === 1 ? '1 pieza' : `${created.length} piezas`;
  // Rótulo del boceto v3: «N proyectos · N elementos»; sin proyectos todavía, cuenta las piezas (16-12-2026).
  const count = [
    projects.length ? (projects.length === 1 ? '1 proyecto' : `${projects.length} proyectos`) : pieces,
    elements.elements.length ? (elements.elements.length === 1 ? '1 elemento' : `${elements.elements.length} elementos`) : null,
  ].filter(Boolean).join(' · ');
  const shownProjects = query.trim() ? projects.filter(p => estudioMatches({ kind: 'plan', threadId: '', title: p.title }, query)) : projects;
  const visible = new Set(shown.map(entry => entry.key));
  return (
    <aside className="estudio-library" aria-labelledby="estudio-library-title">
      <div className="estudio-library-head">
        <div className="estudio-library-heading">
          <p className="module-eyebrow">{checking && !created.length ? 'Tus piezas' : count}</p>
          <div className="estudio-library-title-row">
            {onBack ? (
              <button type="button" className="estudio-library-back" aria-label="Volver a tus proyectos"
                title="Volver a tus proyectos" onClick={onBack}>
                <ArrowLeft size={18} strokeWidth={2} aria-hidden="true" />
              </button>
            ) : null}
            <h2 id="estudio-library-title">Biblioteca</h2>
          </div>
        </div>
        {/* Boceto v3: chat y panel junto al título. */}
        <div className="estudio-library-tools">
          <button type="button" className="estudio-icon-button" aria-label="Hablar con Uony" title="Hablar con Uony"
            onClick={() => setChatPanel(true)}>
            <MessageSquare size={17} strokeWidth={1.8} aria-hidden="true" />
          </button>
          {onCollapse ? (
            <button type="button" className="estudio-icon-button" aria-label="Ocultar la Biblioteca" title="Ocultar la Biblioteca"
              onClick={onCollapse}>
              <PanelLeftClose size={17} strokeWidth={1.8} aria-hidden="true" />
            </button>
          ) : null}
        </div>
      </div>
      <div className="estudio-library-actions">
        <button type="button" className="estudio-secondary estudio-library-new" onClick={askUonyInEstudio}>
          <Plus size={15} strokeWidth={1.9} aria-hidden="true" /> Nuevo proyecto
        </button>
        {/* Las referencias (fotos de personas, productos y lugares) se guardan como Elementos (dueño, 11-12-2026). */}
        <button type="button" className="estudio-secondary estudio-library-new" onClick={onNewElement}>
          <Upload size={15} strokeWidth={1.9} aria-hidden="true" /> Referencias
        </button>
      </div>
      {created.length ? (
        <>
          <label className="sr-only" htmlFor="estudio-search">Buscar en la Biblioteca</label>
          <span className="estudio-library-search-box">
            <Search size={17} strokeWidth={1.8} aria-hidden="true" />
            <input id="estudio-search" className="estudio-library-search" type="search" placeholder="Buscar por nombre o producto"
              value={query} onChange={event => setQuery(event.target.value)} />
          </span>
          {/* Boceto v3: una fila compacta «Filtros · Todos»; el valor abre la lista de tipos. */}
          <label className="estudio-library-filters">
            <span>Filtros</span>
            <select value={filter} onChange={event => setFilter(event.target.value as EstudioLibraryFilter)}>
              {ESTUDIO_LIBRARY_FILTERS.map(option => <option key={option.id} value={option.id}>{option.label}</option>)}
            </select>
          </label>
        </>
      ) : null}
      <EstudioElementsCard state={elements} active={elementsActive} onNew={onNewElement} />
      {entries.filter(entry => library.views[entry.key]?.phase === 'creating').slice(0, 3).map(entry => {
        // Boceto v3: lo que se está creando se ve arriba, con su avance, sin tener que abrirlo.
        const progress = library.views[entry.key]?.card?.progress;
        const step = progress && progress.total > 1 ? ` · escena ${progress.current} de ${progress.total}` : '';
        const width = progress && progress.total > 0 ? Math.max(8, Math.round((progress.current / progress.total) * 100)) : null;
        return (
          <button key={entry.key} type="button" className="estudio-library-progress" onClick={() => onSelect(entry.key)}>
            <strong>Creando{step}</strong>
            <small>{entry.plan.title} · te aviso al terminar</small>
            <span className={clsx('estudio-library-progress-bar', width === null && 'is-indeterminate')} aria-hidden="true">
              <span style={width === null ? undefined : { width: `${width}%` }} />
            </span>
          </button>
        );
      })}
      {shownProjects.length && (filter === 'all' || filter === 'video') ? (
        <ul className="estudio-library-list" aria-label="Proyectos">
          {shownProjects.map(project => {
            const key = estudioProjectKey(project.id);
            const selected = key === selectedKey;
            return (
              <li key={key}>
                <button type="button" className={clsx('estudio-library-item', selected && 'is-selected')}
                  aria-current={selected ? 'true' : undefined} onClick={() => onSelect(key)}>
                  <span className="estudio-library-icon" aria-hidden="true"><Layers size={18} strokeWidth={1.7} /></span>
                  <span className="estudio-library-text">
                    <strong>{project.title}</strong>
                    <small>{estudioProjectDetail(project).replace(/ · (16:9|9:16) · .*$/, '')}</small>
                  </span>
                  <span className={clsx('estudio-library-dot', project.state === 'lista' ? 'is-ready' : project.state === 'creandose' ? 'is-busy' : 'is-draft')} aria-hidden="true" />
                </button>
              </li>
            );
          })}
        </ul>
      ) : null}
      <ul className="estudio-library-list">
        {entries.map(entry => (
          <EstudioLibraryItem key={entry.key} entry={entry} client={client} selected={entry.key === selectedKey}
            hidden={!visible.has(entry.key)} onSelect={onSelect} onState={onState} />
        ))}
      </ul>
      {checking && !created.length ? <p className="estudio-library-note" role="status">Buscando tus piezas…</p> : null}
      {created.length && !shown.length ? <p className="estudio-library-note" role="status">
        {estudioEmptyTitle(filter, query)}</p> : null}
    </aside>
  );
}

/** Clave de un proyecto en la selección de la pantalla (las piezas usan su cotización). */
export function estudioProjectKey(projectId: string): string {
  return `proyecto:${projectId}`;
}

/** Texto de la Biblioteca vacía con un filtro o una búsqueda (boceto v3): dice qué falta, nunca «vídeos» a secas. */
export function estudioEmptyTitle(filter: EstudioLibraryFilter, query: string): string {
  if (query.trim()) return 'Ninguna pieza se llama así.';
  if (filter === 'video') return 'Aún no tienes vídeos.';
  if (filter === 'image') return 'Aún no tienes imágenes.';
  if (filter === 'audio') return 'Aún no tienes voz ni música.';
  return 'Aún no tienes piezas.';
}
