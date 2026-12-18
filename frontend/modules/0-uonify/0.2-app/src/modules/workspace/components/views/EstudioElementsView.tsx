import { useMemo, useRef, useState, type KeyboardEvent } from 'react';
import clsx from 'clsx';
import { CheckSquare, Plus, Trash2, Users } from 'lucide-react';
import { useLocation, useNavigate } from 'react-router';
import type { EstudioClipClient } from '../../api/estudioClip';
import {
  ESTUDIO_ELEMENT_LABELS, ESTUDIO_ELEMENT_TYPES, estudioElementHandle, estudioPhotoCount, httpEstudioElementsClient,
  type EstudioElement, type EstudioElementType, type EstudioElementsClient,
} from '../../api/estudioElements';
import { setChatPanel } from '../../hooks/actions';
import { openGoogleConnection } from '../../hooks/connectionRequest';
import { useEstudioElements, type EstudioElementsState } from '../../hooks/estudioElements';
import { useGoogleCloudReturn } from '../../hooks/googleCloudReturn';
import { EstudioElementCover } from './EstudioElementCover';
import { EstudioElementDialog } from './EstudioElementDialog';
import { EstudioElementViewer } from './EstudioElementViewer';
import { useEstudioLibrary } from './EstudioLibrary';
import { EstudioLibraryPane } from './EstudioLibraryPane';
import { estudioPieceKind } from '../../model/estudioLibrary';
import type { EstudioSoundKind } from '../../api/estudioSounds';
import { EstudioSoundDialog } from './EstudioSoundDialog';
import { announceSoundsChanged, EstudioSoundsGrid, useEstudioSounds } from './EstudioSounds';
import '../../styles/conversation-estudio-cards.css';
import '../../styles/estudio-view.css';
import '../../styles/estudio-elements.css';
import '../../styles/estudio-responsive.css';
import '../../styles/estudio-sounds.css';

// 18-12-2026 (dueño): Voces y Músicas también son Elementos, reutilizables con @ en cualquier vídeo.
type Tab = 'all' | EstudioElementType | EstudioSoundKind;
const TABS: readonly Tab[] = ['all', ...ESTUDIO_ELEMENT_TYPES, 'voice', 'music'];
const isSoundTab = (tab: Tab): tab is EstudioSoundKind => tab === 'voice' || tab === 'music';
const tabLabel = (tab: Tab) => (tab === 'all' ? 'Todos' : tab === 'voice' ? 'Voces' : tab === 'music' ? 'Músicas' : ESTUDIO_ELEMENT_LABELS[tab].many);

/** Estado de la navegación al pasar de Elementos a un vídeo de la Biblioteca. */
export interface EstudioNavigationState { estudioVideo?: string; openElement?: string }

/**
 * Vista de Elementos del Estudio (/espacio/estudio/elementos), paso 4.1 del boceto v3: la Biblioteca a la izquierda
 * y, en el centro, los elementos del cliente por tipo, con «Nuevo elemento». Cada tarjeta lleva de portada su
 * primera foto y abre la ficha del elemento, solo para verlo. Leer la lista, ver fotos y guardarlas no cobra.
 */
export function EstudioElementsView({ client, elementsClient = httpEstudioElementsClient }: {
  client?: EstudioClipClient;
  elementsClient?: EstudioElementsClient;
}) {
  const navigate = useNavigate();
  const location = useLocation();
  const library = useEstudioLibrary();
  const elements = useEstudioElements(elementsClient);
  const [creating, setCreating] = useState(false);
  const [creatingSound, setCreatingSound] = useState<EstudioSoundKind | null>(null);
  const [tab, setTab] = useState<Tab>('all');
  // Las músicas ya creadas y listas de la Biblioteca, para guardarlas como Elemento.
  const musicPieces = useMemo(() => library.entries
    .filter(entry => estudioPieceKind(entry.plan) === 'music' && library.views[entry.key]?.phase === 'ready')
    .map(entry => ({ quoteId: entry.quoteId, title: entry.plan.title || 'Música' })), [library.entries, library.views]);
  // Elemento abierto, por su id: si deja de estar en la lista (otra cuenta, recarga), la ficha se cierra sola.
  const [openId, setOpenId] = useState<string | null>((location.state as EstudioNavigationState | null)?.openElement ?? null);
  const open = elements.elements.find(element => element.id === openId);
  const cloud = useGoogleCloudReturn();
  // Con la ficha abierta la conversación no se puede usar: se cierra y se abre la tarjeta de Google junto al Estudio.
  // 17-12-2026 (dueño): desde Elementos se vuelve a donde estaba; si entró directo, a la pantalla del Estudio.
  const back = () => {
    if (window.history.length > 1 && (window.history.state as { idx?: number } | null)?.idx) navigate(-1);
    else navigate('/espacio/estudio');
  };
  const connectCloud = () => { setOpenId(null); openGoogleConnection(); setChatPanel(true); };

  return (
    <div className="estudio-view">
      <h1 className="sr-only">Estudio</h1>
      <EstudioLibraryPane library={library} elements={elements} client={client} elementsActive
        onSelect={key => navigate('/espacio/estudio', { state: { estudioVideo: key } satisfies EstudioNavigationState })}
        onNewElement={() => setCreating(true)} onBack={back} />
      <EstudioElementsPanel state={elements} tab={tab} onTab={setTab} onNew={() => setCreating(true)} onOpen={element => setOpenId(element.id)}
        cloudReturns={cloud.returns} onRemove={elementsClient.remove} onNewSound={setCreatingSound} />
      {open ? <EstudioElementViewer key={open.id} element={open} client={elementsClient} cloud={cloud} onConnect={connectCloud}
        onClose={() => setOpenId(null)} onChanged={elements.reload} /> : null}
      {creating ? (
        <EstudioElementDialog client={elementsClient} onClose={() => setCreating(false)} onCreated={element => {
          setCreating(false);
          setTab(element.type);
          elements.reload();
        }} />
      ) : null}
      {creatingSound ? (
        <EstudioSoundDialog kind={creatingSound} musicPieces={musicPieces} onClose={() => setCreatingSound(null)} onCreated={sound => {
          setCreatingSound(null);
          setTab(sound.kind);
          announceSoundsChanged();
        }} />
      ) : null}
    </div>
  );
}

/** Centro de la vista: cabecera, pestañas por tipo con su contador, rejilla de tarjetas y nota sobre el parecido. */
export function EstudioElementsPanel({ state, tab, onTab, onNew, onOpen, cloudReturns = 0, onRemove, onNewSound }: {
  state: EstudioElementsState;
  tab: Tab;
  onTab: (tab: Tab) => void;
  onNew: () => void;
  /** Abre la ficha del elemento. */
  onOpen: (element: EstudioElement) => void;
  /** Veces que la conexión de Google ha vuelto a estar lista: las portadas que no se veían se piden otra vez. */
  cloudReturns?: number;
  /** 17-12-2026 (dueño): seleccionar varios elementos y borrarlos de una vez. */
  onRemove?: (elementId: string) => Promise<void>;
  /** 18-12-2026: «Nueva voz» / «Nueva música». Sin él, las pestañas de sonido no se pintan. */
  onNewSound?: (kind: EstudioSoundKind) => void;
}) {
  const sounds = useEstudioSounds();
  const tabsShown = onNewSound ? TABS : TABS.filter(option => !isSoundTab(option));
  const [picking, setPicking] = useState(false);
  const [picked, setPicked] = useState<ReadonlySet<string>>(new Set());
  const [confirm, setConfirm] = useState(false);
  const [removing, setRemoving] = useState(false);
  const [removeError, setRemoveError] = useState<string | null>(null);
  const togglePick = (id: string) => setPicked(current => {
    const next = new Set(current);
    if (next.has(id)) next.delete(id); else next.add(id);
    return next;
  });
  const stopPicking = () => { setPicking(false); setPicked(new Set()); setConfirm(false); setRemoveError(null); };
  const removePicked = async () => {
    if (!onRemove || !picked.size) return;
    setRemoving(true); setRemoveError(null);
    const results = await Promise.allSettled([...picked].map(id => onRemove(id)));
    setRemoving(false);
    state.reload();
    const failedCount = results.filter(result => result.status === 'rejected').length;
    if (failedCount) { setRemoveError(failedCount === 1 ? 'No se ha podido borrar 1 elemento. Inténtalo de nuevo.' : `No se han podido borrar ${failedCount} elementos. Inténtalo de nuevo.`); setConfirm(false); return; }
    stopPicking();
  };
  const tabs = useRef<Record<string, HTMLButtonElement | null>>({});
  const { elements, loading, failed, reload } = state;
  const count = (option: Tab) => (option === 'all' ? elements.length : isSoundTab(option)
    ? (sounds.data ?? []).filter(sound => sound.kind === option).length : elements.filter(element => element.type === option).length);
  const shown = tab === 'all' ? elements : elements.filter(element => element.type === tab);

  // Pestañas accesibles: flechas, Inicio y Fin mueven la selección (patrón WAI-ARIA).
  const onKey = (event: KeyboardEvent<HTMLDivElement>) => {
    const index = tabsShown.indexOf(tab);
    const next = { ArrowRight: index + 1, ArrowLeft: index - 1, Home: 0, End: tabsShown.length - 1 }[event.key];
    if (next === undefined) return;
    event.preventDefault();
    const target = tabsShown[(next + tabsShown.length) % tabsShown.length];
    onTab(target);
    tabs.current[target]?.focus();
  };

  let body;
  if (isSoundTab(tab) && onNewSound) body = <EstudioSoundsGrid kind={tab} onNew={() => onNewSound(tab)} />;
  else if (loading && !elements.length) body = <p className="estudio-library-note" role="status">Buscando tus elementos…</p>;
  else if (failed && !elements.length) {
    body = (
      <div className="estudio-elements-empty" role="status">
        <p>No se han podido cargar tus elementos.</p>
        <button type="button" className="estudio-secondary" onClick={reload}>Reintentar</button>
      </div>
    );
  } else if (!elements.length) {
    body = (
      <div className="estudio-elements-empty">
        <h3>Aún no tienes elementos</h3>
        <p>Crea el primero con de 1 a 3 fotos y úsalo por su nombre en cualquier pieza.</p>
      </div>
    );
  } else if (!shown.length) {
    body = <div className="estudio-elements-empty"><p>No tienes {tabLabel(tab).toLocaleLowerCase('es')} todavía.</p></div>;
  } else {
    body = (
      <ul className="estudio-elements-grid">
        {shown.map(element => (
          <li key={element.id}>
            <button type="button" className={clsx('estudio-element-card', picking && 'is-picking', picked.has(element.id) && 'is-picked')}
              aria-haspopup={picking ? undefined : 'dialog'} aria-pressed={picking ? picked.has(element.id) : undefined}
              onClick={() => (picking ? togglePick(element.id) : onOpen(element))}>
              {picking ? <span className="estudio-element-check" aria-hidden="true">{picked.has(element.id) ? '✓' : ''}</span> : null}
              <EstudioElementCover element={element} cloudReturns={cloudReturns} />
              {/* El espacio separa nombre y tipo al leer el botón en voz alta; en pantalla no ocupa. */}
              <strong>{element.name}</strong>{' '}
              <small>{ESTUDIO_ELEMENT_LABELS[element.type].one} · {estudioPhotoCount(element.photoCount)}</small>{' '}
              <small className="estudio-element-handle">{estudioElementHandle(element.name)}</small>
            </button>
          </li>
        ))}
      </ul>
    );
  }

  return (
    <section className="estudio-stage estudio-elements" aria-labelledby="estudio-elements-title">
      <header className="estudio-stage-head estudio-elements-head">
        <span className="estudio-stage-icon" aria-hidden="true"><Users size={22} strokeWidth={1.6} /></span>
        <div className="estudio-stage-titles">
          <h2 id="estudio-elements-title">Elementos</h2>
          <p>Personajes, productos u objetos, lugares, voces y músicas. Cítalos en el chat con @ y salen siempre iguales.</p>
        </div>
        {onRemove && elements.length && !isSoundTab(tab) ? (
          <button type="button" className={clsx('estudio-secondary', picking && 'is-active')} aria-pressed={picking}
            onClick={() => (picking ? stopPicking() : setPicking(true))}>
            <CheckSquare size={15} strokeWidth={1.8} aria-hidden="true" /> {picking ? 'Cancelar' : 'Seleccionar'}
          </button>
        ) : null}
        <button type="button" className="estudio-elements-new" onClick={() => (isSoundTab(tab) && onNewSound ? onNewSound(tab) : onNew())}>
          <Plus size={16} strokeWidth={1.8} aria-hidden="true" /> {tab === 'voice' ? 'Nueva voz' : tab === 'music' ? 'Nueva música' : 'Nuevo elemento'}
        </button>
      </header>
      {picking ? (
        <div className="estudio-elements-pickbar" role="toolbar" aria-label="Elementos seleccionados">
          <span>{picked.size === 1 ? '1 seleccionado' : `${picked.size} seleccionados`}</span>
          {confirm ? (
            <>
              <span className="estudio-elements-pickbar-ask">¿Borrar {picked.size === 1 ? 'este elemento' : `estos ${picked.size} elementos`} y sus fotos? No se puede deshacer.</span>
              <button type="button" className="estudio-danger" disabled={removing} onClick={() => void removePicked()}>{removing ? 'Borrando…' : 'Sí, borrar'}</button>
              <button type="button" className="estudio-secondary" disabled={removing} onClick={() => setConfirm(false)}>No</button>
            </>
          ) : (
            <button type="button" className="estudio-danger" disabled={!picked.size} onClick={() => setConfirm(true)}>
              <Trash2 size={15} strokeWidth={1.8} aria-hidden="true" /> Borrar
            </button>
          )}
          {removeError ? <span role="alert" className="estudio-elements-pickbar-error">{removeError}</span> : null}
        </div>
      ) : null}
      <div className="estudio-elements-tabs" role="tablist" aria-label="Tipos de elemento" onKeyDown={onKey}>
        {tabsShown.map(option => (
          <button key={option} ref={node => { tabs.current[option] = node; }} type="button" role="tab" id={`estudio-tab-${option}`}
            aria-selected={option === tab} aria-controls="estudio-elements-panel" tabIndex={option === tab ? 0 : -1}
            className={clsx(option === tab && 'is-selected')} onClick={() => onTab(option)}>
            {tabLabel(option)} <span className="estudio-elements-count">{count(option)}</span>
          </button>
        ))}
      </div>
      <div id="estudio-elements-panel" role="tabpanel" aria-labelledby={`estudio-tab-${tab}`}>{body}</div>
      {isSoundTab(tab) ? null : <p className="estudio-stage-note estudio-elements-note">
        Se crean con tus fotos. El parecido se cuida en cada escena, aunque no siempre es perfecto.
      </p>}
    </section>
  );
}
