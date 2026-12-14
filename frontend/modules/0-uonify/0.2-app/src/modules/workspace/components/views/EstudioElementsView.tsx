import { useRef, useState, type KeyboardEvent } from 'react';
import clsx from 'clsx';
import { Plus, Users } from 'lucide-react';
import { useNavigate } from 'react-router';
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
import '../../styles/conversation-estudio-cards.css';
import '../../styles/estudio-view.css';
import '../../styles/estudio-elements.css';
import '../../styles/estudio-responsive.css';

type Tab = 'all' | EstudioElementType;
const TABS: readonly Tab[] = ['all', ...ESTUDIO_ELEMENT_TYPES];
const tabLabel = (tab: Tab) => (tab === 'all' ? 'Todos' : ESTUDIO_ELEMENT_LABELS[tab].many);

/** Estado de la navegación al pasar de Elementos a un vídeo de la Biblioteca. */
export interface EstudioNavigationState { estudioVideo?: string }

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
  const library = useEstudioLibrary();
  const elements = useEstudioElements(elementsClient);
  const [creating, setCreating] = useState(false);
  const [tab, setTab] = useState<Tab>('all');
  // Elemento abierto, por su id: si deja de estar en la lista (otra cuenta, recarga), la ficha se cierra sola.
  const [openId, setOpenId] = useState<string | null>(null);
  const open = elements.elements.find(element => element.id === openId);
  const cloud = useGoogleCloudReturn();
  // Con la ficha abierta la conversación no se puede usar: se cierra y se abre la tarjeta de Google junto al Estudio.
  const connectCloud = () => { setOpenId(null); openGoogleConnection(); setChatPanel(true); };

  return (
    <div className="estudio-view">
      <h1 className="sr-only">Estudio</h1>
      <EstudioLibraryPane library={library} elements={elements} client={client} elementsActive
        onSelect={key => navigate('/espacio/estudio', { state: { estudioVideo: key } satisfies EstudioNavigationState })}
        onNewElement={() => setCreating(true)} />
      <EstudioElementsPanel state={elements} tab={tab} onTab={setTab} onNew={() => setCreating(true)} onOpen={element => setOpenId(element.id)}
        cloudReturns={cloud.returns} />
      {open ? <EstudioElementViewer key={open.id} element={open} client={elementsClient} cloud={cloud} onConnect={connectCloud}
        onClose={() => setOpenId(null)} onChanged={elements.reload} /> : null}
      {creating ? (
        <EstudioElementDialog client={elementsClient} onClose={() => setCreating(false)} onCreated={element => {
          setCreating(false);
          setTab(element.type);
          elements.reload();
        }} />
      ) : null}
    </div>
  );
}

/** Centro de la vista: cabecera, pestañas por tipo con su contador, rejilla de tarjetas y nota sobre el parecido. */
export function EstudioElementsPanel({ state, tab, onTab, onNew, onOpen, cloudReturns = 0 }: {
  state: EstudioElementsState;
  tab: Tab;
  onTab: (tab: Tab) => void;
  onNew: () => void;
  /** Abre la ficha del elemento. */
  onOpen: (element: EstudioElement) => void;
  /** Veces que la conexión de Google ha vuelto a estar lista: las portadas que no se veían se piden otra vez. */
  cloudReturns?: number;
}) {
  const tabs = useRef<Record<string, HTMLButtonElement | null>>({});
  const { elements, loading, failed, reload } = state;
  const count = (option: Tab) => (option === 'all' ? elements.length : elements.filter(element => element.type === option).length);
  const shown = tab === 'all' ? elements : elements.filter(element => element.type === tab);

  // Pestañas accesibles: flechas, Inicio y Fin mueven la selección (patrón WAI-ARIA).
  const onKey = (event: KeyboardEvent<HTMLDivElement>) => {
    const index = TABS.indexOf(tab);
    const next = { ArrowRight: index + 1, ArrowLeft: index - 1, Home: 0, End: TABS.length - 1 }[event.key];
    if (next === undefined) return;
    event.preventDefault();
    const target = TABS[(next + TABS.length) % TABS.length];
    onTab(target);
    tabs.current[target]?.focus();
  };

  let body;
  if (loading && !elements.length) body = <p className="estudio-library-note" role="status">Buscando tus elementos…</p>;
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
            <button type="button" className="estudio-element-card" aria-haspopup="dialog" onClick={() => onOpen(element)}>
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
          <p>Personajes, productos u objetos y lugares con tus fotos. Cítalos en el chat con @ y salen siempre iguales.</p>
        </div>
        <button type="button" className="estudio-elements-new" onClick={onNew}>
          <Plus size={16} strokeWidth={1.8} aria-hidden="true" /> Nuevo elemento
        </button>
      </header>
      <div className="estudio-elements-tabs" role="tablist" aria-label="Tipos de elemento" onKeyDown={onKey}>
        {TABS.map(option => (
          <button key={option} ref={node => { tabs.current[option] = node; }} type="button" role="tab" id={`estudio-tab-${option}`}
            aria-selected={option === tab} aria-controls="estudio-elements-panel" tabIndex={option === tab ? 0 : -1}
            className={clsx(option === tab && 'is-selected')} onClick={() => onTab(option)}>
            {tabLabel(option)} <span className="estudio-elements-count">{count(option)}</span>
          </button>
        ))}
      </div>
      <div id="estudio-elements-panel" role="tabpanel" aria-labelledby={`estudio-tab-${tab}`}>{body}</div>
      <p className="estudio-stage-note estudio-elements-note">
        Se crean con tus fotos. El parecido se cuida en cada escena, aunque no siempre es perfecto.
      </p>
    </section>
  );
}
