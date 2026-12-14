import { useEffect, useId, useRef, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { AccountDeletionControl, currentAccountEmail, useSession } from '@/modules/auth';
import { AmazonConversationConnection, AmazonVendorConversationConnection } from '@/modules/amazon';
import { CONNECTION_READY, GoogleCloudConnection } from '@/modules/cloud';
import { DriveConnectionSettings } from '@/modules/drive';
import { BlenderConnectionSettings } from '@/modules/blender';
import { ErpConversationConnection } from '@/modules/erp';
import { api } from '@/shared/api/client';
import { Icon } from '@/shared/ui';
import { useConversationShown } from '../hooks/conversationShown';
import { isConnectionProvider, type ConnectionProvider } from '../model/connectionActions';
import { NEXUS_APPS } from '../../../../../0.3-nexus/src/model/nexusCatalog';
import '../styles/connection-center.css';
import '../styles/universal-conversation-connection.css';

interface CardOptions {
  /** Pedida por el cliente desde el compositor: nace desplegada. */
  initiallyExpanded?: boolean;
  /** Cambia con cada petición del cliente: la tarjeta se despliega aunque estuviera recogida. */
  expandRequest?: number;
  /** La conexión ha quedado lista y la tarjeta se ha recogido. */
  onSettled?: () => void;
  /** Retira la tarjeta entera; solo la que el propio cliente abrió. */
  onDismiss?: () => void;
}
interface Props extends CardOptions { provider: ConnectionProvider; account: string }
type LocalProvider = Exclude<ConnectionProvider, 'amazon' | 'amazon-vendor' | 'account' | 'erp'>;
interface Snapshot {
  status?: string;
  connection?: { status: string; projectId?: string | null; checks?: { ready: boolean } | null };
}
const RESOURCES = {
  cloud: { key: 'google-cloud', path: '/connections/google-cloud' },
  drive: { key: 'google-drive', path: '/connections/google-drive' },
  blender: { key: 'blender-connection', path: '/connections/blender-local' },
} as const;

/** Reutiliza los permisos de Nexus sin cambiar de página ni ejecutar acciones de IA. */
export function ConversationConnection(props: Props) {
  if (!isConnectionProvider(props.provider)) return null;
  return <AccountConnection key={`${props.account}:${props.provider}`} {...props} />;
}

function AccountConnection({ provider, account, ...options }: Props) {
  const session = useSession();
  if (!account || session.user?.email !== account || currentAccountEmail() !== account) {
    return <p className="conversation-connection-session" role="status">Recupera tu sesión para gestionar esta conexión.</p>;
  }
  if (provider === 'account') return <AccountDeletionControl account={account} presentation="conversation" />;
  if (provider === 'erp') return <ErpConversationConnection />;
  if (provider === 'amazon-vendor') return <AmazonVendorConversationConnection account={account} />;
  return provider === 'amazon' ? <AmazonConversationConnection account={account} /> : <ConnectionCard provider={provider} account={account} {...options} />;
}

function ConnectionCard({ provider, account, initiallyExpanded = false, expandRequest, onSettled, onDismiss }: CardOptions & { provider: LocalProvider; account: string }) {
  const app = NEXUS_APPS.find(item => item.id === provider)!;
  const resource = RESOURCES[provider];
  const cache = useQueryClient();
  // Desplegada dentro de una conversación oculta tampoco está a la vista.
  const inView = useConversationShown();
  const state = useQuery({
    queryKey: [resource.key, account],
    queryFn: ({ signal }) => {
      if (currentAccountEmail() !== account) throw new Error('Tu sesión ha cambiado.');
      return api.get<Snapshot>(resource.path, { signal });
    },
    retry: false, staleTime: 0, refetchOnWindowFocus: false,
  });
  const [expanded, setExpanded] = useState(initiallyExpanded);
  const [opened, setOpened] = useState(initiallyExpanded);
  const [settled, setSettled] = useState(false);
  const [busy, setBusy] = useState(false);
  // La tarjeta de Google avisa mientras su «conectado» guardado no está confirmado.
  const [doubt, setDoubt] = useState<'checking' | 'failed' | null>(null);
  // La tarjeta de Google avisa mientras Uonify espera algo del cliente (condiciones, datos de la cuenta): no es Google quien falla.
  // Da el título de lo que pide; vacío mientras todavía no lo sabe, y entonces la cabecera no da la conexión por buena.
  const [held, setHeld] = useState<string | null>(null);
  // La tarjeta de Google avisa mientras enseña un proyecto por preparar o preparándose.
  const [preparing, setPreparing] = useState<'pending' | 'running' | null>(null);
  // Frase con la que se recoge: la de la propia tarjeta de Google cuando la da (p. ej., un proyecto recién preparado).
  const [readyText, setReadyText] = useState<string | null>(null);
  const [request, setRequest] = useState(expandRequest);
  if (request !== expandRequest) {
    setRequest(expandRequest); setOpened(true); setExpanded(true); setSettled(false);
  }
  const trigger = useRef<HTMLButtonElement>(null);
  const panel = useRef<HTMLDivElement>(null);
  const shown = useRef(expandRequest);
  useEffect(() => {
    if (shown.current === expandRequest) return;
    shown.current = expandRequest;
    requestAnimationFrame(() => panel.current?.focus());
  }, [expandRequest]);
  // El panel tiene desplazamiento propio: en cada fase de la preparación, su título queda a la vista sin buscarlo.
  useEffect(() => { if (preparing) panel.current?.querySelector('.cld-preparation > header')?.scrollIntoView?.({ block: 'nearest' }); }, [preparing]);
  const previous = useRef<string | null>(null);
  const id = useId();
  const status = state.data?.connection?.status ?? state.data?.status;
  const connected = !state.isError && status === 'connected';
  const ready = connected && (provider !== 'cloud' || !!state.data?.connection?.checks?.ready);
  const signature = JSON.stringify([status, state.data?.connection?.projectId, state.data?.connection?.checks?.ready]);
  const refreshRelated = () => {
    if (currentAccountEmail() !== account || busy) return;
    void cache.invalidateQueries({ queryKey: ['uony-services', account] });
    if (provider === 'cloud') void cache.invalidateQueries({ queryKey: ['uony-options', account] });
  };
  useEffect(() => {
    if (!state.data || state.isError) return;
    if (previous.current !== null && previous.current !== signature && currentAccountEmail() === account) {
      void cache.invalidateQueries({ queryKey: ['uony-services', account] });
      if (provider === 'cloud') void cache.invalidateQueries({ queryKey: ['uony-options', account] });
    }
    previous.current = signature;
  }, [account, cache, provider, signature, state.data, state.isError]);
  const toggle = () => {
    if (currentAccountEmail() !== account || busy) return;
    if (expanded) {
      setExpanded(false); refreshRelated();
      requestAnimationFrame(() => trigger.current?.focus());
    } else {
      setOpened(true); setExpanded(true); setSettled(false);
      requestAnimationFrame(() => panel.current?.focus());
    }
  };
  /** Ya está gestionada: la tarjeta lo dice y se recoge para dejar seguir con el trabajo. */
  const settle = () => {
    if (currentAccountEmail() !== account) return;
    setSettled(true); setExpanded(false);
    void cache.invalidateQueries({ queryKey: ['uony-services', account] });
    if (provider === 'cloud') void cache.invalidateQueries({ queryKey: ['uony-options', account] });
    onSettled?.();
    // Una preparación puede terminar mientras el cliente escribe en otro sitio: el foco no se le quita.
    const elsewhere = document.activeElement && document.activeElement !== document.body && !panel.current?.contains(document.activeElement);
    if (!elsewhere) requestAnimationFrame(() => trigger.current?.focus());
  };
  const settleCloud = (message: string) => { setReadyText(message); settle(); };
  const label = state.isPending ? 'Comprobando conexión' : state.isError ? 'No se pudo comprobar'
    : connected && held !== null ? held || 'Comprobando conexión'
    : connected && doubt === 'checking' ? 'Comprobando conexión' : connected && doubt === 'failed' ? 'No se pudo comprobar'
    : provider === 'cloud' && connected && preparing ? preparing === 'running' ? 'Preparando el proyecto' : 'Proyecto por preparar'
      : provider === 'cloud' && connected && !ready ? 'Proyecto por configurar'
      : connected ? 'Conectado' : status === 'offline' ? 'Equipo sin conexión' : status === 'reauthorize' ? 'Requiere autorización' : 'Sin conectar';
  return <section className="conversation-connection-card" aria-label={`Conexión con ${app.name} en esta conversación`}>
    <header className="conversation-connection-header">
      <span className={`nxs-logo nxs-logo-${provider}`}><img src={`/assets/brands/${app.icon}`} alt="" width="36" height="36" /></span>
      <div><h3>{app.name}</h3><span className="conversation-connection-state" role="status">{label}</span></div>
      {onDismiss ? <button type="button" className="conversation-connection-close" aria-label={`Cerrar conexión con ${app.name}`} disabled={busy} onClick={onDismiss}><Icon name="x" /></button>
        : expanded && <button type="button" ref={trigger} className="conversation-connection-close" aria-label={`Cerrar configuración de ${app.name}`} aria-expanded={expanded} aria-controls={id} disabled={busy} onClick={toggle}><Icon name="x" /></button>}
    </header>
    {!expanded && <>
      {settled && ready ? <p className="conversation-connection-ready" role="status">{provider === 'cloud' ? readyText ?? CONNECTION_READY : `Listo: ${app.name} está conectado. Ya puedes seguir.`}</p> : <p>{provider === 'cloud' ? connected ? 'Gestiona tu cuenta de Google y el proyecto de IA sin salir de esta conversación.' : 'Configura tu cuenta de Google y el proyecto para trabajar con Uony.' : provider === 'drive' ? connected ? 'Tu Drive está conectado. Gestiona el acceso sin salir de esta conversación.' : 'Autoriza Drive aquí. Elegirás tus materiales cuando prepares un producto.' : 'Consulta y gestiona tu equipo. El trabajo 3D vive en la ficha del producto.'}</p>}
      <button type="button" ref={trigger} className="conversation-connection-manage" aria-controls={id} aria-expanded={false} onClick={toggle}>Gestionar {app.name}</button>
    </>}
    {opened && <div id={id} ref={panel} className="conversation-connection-panel" tabIndex={-1} hidden={!expanded} onKeyDown={event => {
      if (event.key !== 'Escape') return;
      event.stopPropagation();
      // La que el cliente abrió se retira entera, como con su aspa; las demás se recogen.
      if (!onDismiss) toggle(); else if (!busy) onDismiss();
    }}>
      {provider === 'cloud' ? <GoogleCloudConnection account={account} onBusyChange={setBusy} onReady={settleCloud} onPreparing={setPreparing} short checkPermission onUnconfirmed={setDoubt} onHeld={setHeld} visible={expanded && inView} /> : provider === 'drive' ? <DriveConnectionSettings account={account} onBusyChange={setBusy} onConnected={settle} /> : <BlenderConnectionSettings account={account} onBusyChange={setBusy} onConnected={settle} />}
    </div>}
  </section>;
}
