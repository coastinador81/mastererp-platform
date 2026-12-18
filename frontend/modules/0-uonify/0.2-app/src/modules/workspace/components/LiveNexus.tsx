import { useEffect, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Search, RefreshCw, Plus, ChevronRight, Check, Link2, X, ShieldCheck } from 'lucide-react';
import { currentAccountEmail } from '@/modules/auth';
import { useMastererp } from '@/modules/erp';
import { GoogleCloudConnection } from '@/modules/cloud';
import { DriveConnectionSettings } from '@/modules/drive';
import { AmazonConnectionSettings, AmazonVendorConnectionSettings, clearAmazonIntent, useAmazonConnection, useAmazonIntent, useAmazonVendorConnection } from '@/modules/amazon';
import { BlenderConnectionSettings, useBlenderConnection } from '@/modules/blender';
import { SOCIAL_NETWORK_IDS, SocialConnectionSettings, useSocialNetworks, type SocialNetworkId } from '@/modules/social';
import { Dialog } from '@/shared/ui';
import { useServiceStatus } from '../hooks/serviceStatus';
import { NEXUS_APP_DETAILS, NEXUS_APPS, NEXUS_CONNECTOR_ICONS, NEXUS_CONNECTORS, NEXUS_PLATFORMS, type NexusApp, type NexusConnector } from '../../../../../0.3-nexus/src/model/nexusCatalog';
import { NexusConnectorPanel } from './nexus/NexusConnectorPanel';
import { ShippingProviderEntry } from './nexus/ShippingProviderEntry';
import { PaymentProviderEntry } from './nexus/PaymentProviderEntry';
import { VOICE_CONNECTION_KEY, VoiceAccountSettings } from './nexus/VoiceAccountSettings';
import { getVoiceConnection } from '../api/estudioSounds';
import '../styles/connection-center.css';
import '../styles/nexus-connector.css';

const markOf = (connector: NexusConnector) => NEXUS_PLATFORMS.find(platform => platform.id === connector.platform)?.mark ?? '+';

/** Logotipo del conector (como los de Google Cloud o Drive); sin icono, la marca de su plataforma. */
function ConnectorLogo({ connector }: { connector: NexusConnector }) {
  const icon = NEXUS_CONNECTOR_ICONS[connector.id];
  return icon
    ? <span className={`nxs-logo nxs-logo-${connector.id}`}><img src={`/assets/brands/${icon}`} alt="" /></span>
    : <span className="nxs-logo nxs-mark" aria-hidden="true">{markOf(connector)}</span>;
}

/** Catálogo de conexiones: cada una se conecta con su flujo real o explica en su ficha por qué aún no se puede. */
export function LiveNexus() {
  const account = currentAccountEmail() ?? '';
  const erpStatus = useMastererp(value => value.status);
  const checkErp = useMastererp(value => value.check);
  useEffect(() => { if (erpStatus === 'idle') void checkErp(); }, [erpStatus, checkErp]);
  const canManageConnections = useMastererp(state => state.context?.permissions.includes('uonify.connections.manage') ?? false);
  const state = useServiceStatus();
  const amazon = useAmazonConnection(account);
  const vendor = useAmazonVendorConnection(account);
  const blender = useBlenderConnection(account);
  const social = useSocialNetworks();
  const voice = useQuery({ queryKey: VOICE_CONNECTION_KEY, queryFn: ({ signal }) => getVoiceConnection(signal), staleTime: 60_000 });
  const isSocial = (id: string): id is SocialNetworkId => (SOCIAL_NETWORK_IDS as readonly string[]).includes(id);
  const amazonIntent = useAmazonIntent(value => value.pending);
  const cache = useQueryClient();
  const [filter, setFilter] = useState<'all' | 'connected'>('all');
  const [search, setSearch] = useState('');
  const [selection, setSelected] = useState<NexusApp | null>(null);
  const [connector, setConnector] = useState<NexusConnector | null>(() => {
    const query = new URLSearchParams(window.location.search);
    const stripe = /^[a-f0-9]{64}$/.test(query.get('state') || '');
    const paypal = /^[a-f0-9]{64}$/.test(query.get('paypal_state') || '');
    return NEXUS_CONNECTORS.find(item => item.id === (stripe ? 'payments-stripe' : paypal ? 'payments-paypal' : '')) ?? null;
  });
  const [blenderPair, setBlenderPair] = useState(() => new URLSearchParams(window.location.search).get('blenderPair'));
  const [pairDismissed, setPairDismissed] = useState(false);
  const amazonApp = NEXUS_APPS.find(app => app.id === 'amazon')!;
  const blenderApp = NEXUS_APPS.find(app => app.id === 'blender')!;
  const selected = blenderPair && !pairDismissed ? blenderApp : amazonIntent ? amazonApp : selection;
  const handleIntent = () => { setSelected(amazonApp); clearAmazonIntent(); };
  const handleBlenderPair = () => {
    const url = new URL(window.location.href);
    url.searchParams.delete('blenderPair');
    window.history.replaceState(window.history.state, '', `${url.pathname}${url.search}${url.hash}`);
    setBlenderPair(null); setSelected(blenderApp);
  };
  // Seller y Vendor tienen consulta propia: mientras carga o falla, su fila lo dice y no ofrece conectar a ciegas.
  const own = (id: string) => id === 'amazon' ? amazon : id === 'amazon-vendor' ? vendor : isSocial(id) ? social : null;
  // Si su última comprobación falla, el estado de antes ya no vale: ni «Conectado» ni cuenta entre las conectadas.
  const status = (id: string) => own(id)?.isError ? undefined : id === 'cloud' ? state.data?.googleCloud : id === 'drive' ? state.data?.drive : id === 'amazon' ? amazon.data?.connection?.status : id === 'amazon-vendor' ? vendor.data?.connection?.status : id === 'blender' ? blender.data?.status : id === 'elevenlabs' ? (voice.data?.ready ? 'connected' : undefined) : isSocial(id) ? social.data?.networks?.find(item => item.id === id)?.status : undefined;
  const connected = (id: string) => status(id) === 'connected';
  const total = NEXUS_APPS.filter(app => connected(app.id)).length;
  const query = search.trim().toLocaleLowerCase('es');
  const matches = (text: string) => text.toLocaleLowerCase('es').includes(query);
  const apps = NEXUS_APPS.filter(app => matches(`${app.name} ${app.description} ${app.category}`) && (filter === 'all' || connected(app.id)));
  const connectors = filter === 'connected' ? [] : NEXUS_CONNECTORS.filter(item => {
    const platform = NEXUS_PLATFORMS.find(entry => entry.id === item.platform)?.name ?? '';
    return matches(`${item.name} ${item.description} ${item.category} ${platform}`);
  });
  const refresh = (providers = true) => {
    void state.refetch();
    void amazon.refetch();
    void vendor.refetch();
    void blender.refetch();
    void social.refetch();
    if (providers) for (const key of ['nexus-providers', 'nexus-stripe', 'nexus-paypal']) void cache.invalidateQueries({ queryKey: [key, account] });
    // Al conectar o cambiar de proyecto, el chat necesita su catálogo actual.
    void cache.invalidateQueries({ queryKey: ['uony-options', account] });
  };
  const close = () => { setSelected(null); setConnector(null); setPairDismissed(true); clearAmazonIntent(); if (!connector) refresh(false); };
  const appRow = (app: NexusApp) => {
    const probe = own(app.id);
    const checking = !!probe?.isLoading;
    const failed = !!probe?.isError;
    const label = connected(app.id) ? 'Gestionar' : 'Conectar';
    return <li key={app.id} className="nxs-app">
      <button className="nxs-app-main" onClick={() => setSelected(app)} aria-label={`Ver ${app.name}`}>
        <span className={`nxs-logo nxs-logo-${app.id}`}><img src={`/assets/brands/${app.icon}`} alt="" /></span>
        <span className="nxs-app-copy"><strong>{app.name}</strong><span>{app.description}</span>
          {connected(app.id) && <small className="nxs-connected"><Check size={12} /> Conectado</small>}
          {status(app.id) === 'reauthorize' && <small>Requiere autorización</small>}
          {status(app.id) === 'offline' && <small>Equipo sin conexión</small>}
          {status(app.id) === 'app_pending' && <small>En revisión por la red</small>}
          {checking && <small>Comprobando conexión…</small>}
          {failed && <small>No se pudo comprobar</small>}
        </span>
      </button>
      {checking ? <button className="nxs-app-action" disabled aria-label={`Comprobando ${app.name}`}><RefreshCw size={17} className="nxs-spin" /></button>
        : failed ? <button className="nxs-app-action" disabled={probe.isFetching} onClick={() => void probe.refetch()} aria-label={`Reintentar ${app.name}`} title={`Reintentar ${app.name}`}><RefreshCw size={17} className={probe.isFetching ? 'nxs-spin' : ''} /></button>
        : <button className={`nxs-app-action ${connected(app.id) ? 'is-connected' : ''}`} onClick={() => setSelected(app)} aria-label={`${label} ${app.name}`} title={`${label} ${app.name}`}>
          {connected(app.id) ? <ChevronRight size={18} /> : <Plus size={19} />}
        </button>}
    </li>;
  };
  const connectorRow = (item: NexusConnector) => <li key={item.id} className="nxs-app">
    <button className="nxs-app-main" onClick={() => setConnector(item)} aria-label={`Ver ${item.name}`}>
      <ConnectorLogo connector={item} />
      <span className="nxs-app-copy"><strong>{item.name}</strong><span>{item.description}</span></span>
    </button>
    <button className="nxs-app-action" onClick={() => setConnector(item)} aria-label={`Conectar ${item.name}`} title={`Conectar ${item.name}`}><Plus size={19} /></button>
  </li>;
  const dialogTitle = connector
    ? <span className="nxs-dialog-title"><ConnectorLogo connector={connector} />{connector.name}</span>
    : selected && <span className="nxs-dialog-title"><span className={`nxs-logo nxs-logo-${selected.id}`}><img src={`/assets/brands/${selected.icon}`} alt="" /></span>{selected.name}</span>;
  const selectedDetails = selected ? NEXUS_APP_DETAILS[selected.id] : undefined;
  const fetching = state.isFetching || amazon.isFetching || vendor.isFetching || blender.isFetching || social.isFetching;
  return <section className="nxs-page">
    <header className="nxs-header">
      <div><p className="nxs-eyebrow">TUS HERRAMIENTAS, CONECTADAS</p><h1>Nexus</h1><p>Todo lo que necesitas, en tu espacio Uonify.</p></div>
      <div className="nxs-tools"><label className="nxs-search"><Search size={16} aria-hidden="true" /><input type="search" aria-label="Buscar conexiones" placeholder="Buscar conexiones" value={search} onChange={event => setSearch(event.target.value)} />{search && <button onClick={() => setSearch('')} aria-label="Limpiar búsqueda"><X size={14} /></button>}</label>
        <button className="nxs-icon-button" aria-label="Actualizar conexiones" title="Actualizar conexiones" disabled={fetching} onClick={() => refresh()}><RefreshCw size={17} className={fetching ? 'nxs-spin' : ''} /></button>
      </div>
    </header>
    <nav className="nxs-filters" aria-label="Filtrar conexiones">
      <button aria-pressed={filter === 'all'} onClick={() => setFilter('all')}>Todas</button>
      <button aria-pressed={filter === 'connected'} onClick={() => setFilter('connected')}>Conectadas <span>{total}</span></button>
    </nav>
    {state.isPending ? <p className="nxs-empty" role="status">Comprobando tus conexiones…</p> : state.isError ? <div className="nxs-empty" role="alert"><p>No hemos podido cargar tus conexiones.</p><button className="nxs-text-button" onClick={() => void state.refetch()}>Volver a intentarlo</button></div> : <>
      {apps.length > 0 && <section className="nxs-group" aria-labelledby="nxs-available"><header><h2 id="nxs-available">{filter === 'connected' ? 'Tus conexiones' : 'Disponibles para ti'}</h2><span>{apps.length}</span></header><ul className="nxs-grid">{apps.map(appRow)}</ul></section>}
      {NEXUS_PLATFORMS.map(platform => {
        const items = connectors.filter(item => item.platform === platform.id);
        return items.length > 0 && <section key={platform.id} className="nxs-group" aria-labelledby={`nxs-platform-${platform.id}`}>
          <header><h2 id={`nxs-platform-${platform.id}`}>{platform.name}</h2><span>{items.length}</span></header>
          <p className="nxs-group-summary">{platform.summary}</p>
          <ul className="nxs-grid">{items.map(connectorRow)}</ul>
        </section>;
      })}
      {!apps.length && !connectors.length && <div className="nxs-empty" role="status"><Link2 size={24} /><h2>{search ? 'No encontramos esa conexión' : 'Tu próxima conexión empieza aquí'}</h2><p>{search ? 'Prueba con otro nombre o explora todas las herramientas.' : 'Conecta una herramienta y aparecerá en este espacio.'}</p><button className="nxs-text-button" onClick={() => { setSearch(''); setFilter('all'); }}>Ver todas las conexiones</button></div>}
    </>}
    <footer className="nxs-footer"><ShieldCheck size={16} /><span>Tú decides qué conectar. Tus permisos se gestionan con cada aplicación.</span></footer>
    <Dialog open={!!selected || !!connector} onClose={close} title={dialogTitle} size="md" className="nxs-dialog">
      {connector?.id === 'payments-stripe' || connector?.id === 'payments-paypal' ? <PaymentProviderEntry key={connector.id} connector={connector} canManage={canManageConnections} />
        : connector?.platform === 'shipping' ? <ShippingProviderEntry connector={connector} />
        : connector ? <NexusConnectorPanel key={connector.id} name={connector.name} details={connector} />
        : selected && selectedDetails ? <NexusConnectorPanel key={selected.id} name={selected.name} details={selectedDetails} />
        : selected?.id === 'cloud' ? <GoogleCloudConnection account={account} /> : selected?.id === 'drive' ? <DriveConnectionSettings account={account} /> : selected?.id === 'amazon' ? <AmazonConnectionSettings account={account} intentId={amazonIntent?.id} onIntentHandled={handleIntent} /> : selected?.id === 'amazon-vendor' ? <AmazonVendorConnectionSettings account={account} /> : selected && isSocial(selected.id) ? <SocialConnectionSettings key={selected.id} network={selected.id} /> : selected?.id === 'elevenlabs' ? <VoiceAccountSettings /> : selected?.id === 'blender' ? <BlenderConnectionSettings key={account} account={account} pairId={blenderPair} onPairHandled={handleBlenderPair} /> : null}
    </Dialog>
  </section>;
}
