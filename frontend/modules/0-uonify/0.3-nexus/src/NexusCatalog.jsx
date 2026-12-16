import React, {useMemo, useState} from 'react';
import {NEXUS_APPS, NEXUS_CONNECTORS, NEXUS_PLATFORMS, STRIPE_SETUP_OPTIONS} from './model/nexusCatalog.ts';
import {resumeStripeOnboarding, startStripeOnboarding} from './api/stripeOnboarding.js';
import StripeConnectionPanel from './StripeConnectionPanel.jsx';
import PayPalConnectionPanel from './PayPalConnectionPanel.jsx';
import {paypalReturn} from './api/paypalOnboarding.js';

const ACTIVE_IN_UONIFY = new Set(['cloud', 'drive', 'blender', 'amazon', 'amazon-vendor']);
const normalize = value => value.normalize('NFD').replace(/\p{Diacritic}/gu, '').toLowerCase();

export function ConnectorDialog({item, onClose, canManage, workspace, eligibility, stripeConnection, onStripeConnectionChanged, paypalConnection, onPayPalConnectionChanged, embedded = false, ActionButton = 'button'}) {
  const [setupMode, setSetupMode] = useState(null);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');
  if (!item) return null;
  const active = ACTIVE_IN_UONIFY.has(item.id);
  const providerCode = item.id.startsWith('payments-') ? item.id.slice('payments-'.length) : null;
  const provider = eligibility?.value?.providers?.find(value => value.provider_code === providerCode);
  const unavailable = provider && !provider.eligible;
  const beginStripe = async () => {
    if (!setupMode || submitting) return;
    setSubmitting(true); setError('');
    try {
      const destination = await startStripeOnboarding(workspace, setupMode);
      window.location.assign(destination);
    } catch (reason) {
      setError(reason?.message || 'No se pudo iniciar la conexión con Stripe. Intenta nuevamente.');
      setSubmitting(false);
    }
  };
  const resumeStripe = async () => {
    if (submitting) return;
    setSubmitting(true); setError('');
    try { window.location.assign(await resumeStripeOnboarding(workspace)); }
    catch (reason) { setError(reason?.message || 'No se pudo continuar la verificación de Stripe.'); setSubmitting(false); }
  };
  const content = <>
      <p className="nxs-provider-intro">{item.does || item.description}</p>
      {!embedded && item.uony?.length ? <><h3>Qué podrá hacer Uony</h3><ul>{item.uony.map(value => <li key={value}>{value}</li>)}</ul></> : null}
      {item.permissions?.length ? <details className="nxs-provider-permissions"><summary>Permisos de la conexión</summary><ul>{item.permissions.map(value => <li key={value}>{value}</li>)}</ul></details> : null}
      {unavailable ? <p className="nexus-dialog-note" role="status">No disponible para empresas con país legal {eligibility.value.country_code}. {provider.reason}</p>
        : item.id === 'payments-paypal' ? <PayPalConnectionPanel key={`${workspace.tenant}:${workspace.company}`} workspace={workspace} canManage={canManage} eligibility={eligibility?.value} connection={paypalConnection} onChanged={onPayPalConnectionChanged} ActionButton={ActionButton}/>
        : item.id === 'payments-stripe' && stripeConnection?.status === 'CONNECTED'
          ? <StripeConnectionPanel connection={stripeConnection} workspace={workspace} canManage={canManage}
              onChanged={onStripeConnectionChanged} ActionButton={ActionButton} />
        : item.id === 'payments-stripe' && stripeConnection?.status === 'ACTION_REQUIRED'
          ? <section className="nexus-provider-setup"><p className="nexus-dialog-note" role="status">La cuenta Stripe está creada, pero aún requiere completar su verificación.</p><ActionButton type="button" className="nexus-primary" disabled={submitting} onClick={resumeStripe}>{submitting ? 'Abriendo Stripe…' : 'Continuar verificación'}</ActionButton>{error ? <p className="nexus-dialog-note is-error" role="alert">{error}</p> : null}</section>
        : item.id === 'payments-stripe' && canManage ? <section className="nexus-provider-setup" aria-labelledby="nexus-provider-setup-title">
        <h3 id="nexus-provider-setup-title">¿Cómo quieres empezar?</h3>
        <p>La cuenta pertenece a tu empresa. NEXUS solo conservará una referencia segura y el estado de la autorización.</p>
        <div className="nexus-setup-options" role="radiogroup" aria-label="Tipo de cuenta Stripe">{STRIPE_SETUP_OPTIONS.map(option => <ActionButton key={option.id} type="button" role="radio" aria-checked={setupMode === option.id} className={setupMode === option.id ? 'is-selected' : ''} onClick={() => setSetupMode(option.id)}><strong>{option.title}</strong><span>{option.description}</span></ActionButton>)}</div>
        <div className="nexus-provider-actions">
          <ActionButton type="button" className="nexus-primary" disabled={!setupMode || submitting} onClick={beginStripe}>{submitting ? 'Abriendo Stripe…' : 'Continuar con Stripe'}</ActionButton>
          {error ? <p className="nexus-dialog-note is-error" role="alert">{error}</p> : <p className="nexus-dialog-note" role="status">{setupMode ? 'Stripe se abrirá en un entorno seguro para continuar el alta.' : 'Selecciona una opción para continuar.'}</p>}
        </div>
      </section>
        : !canManage ? <p className="nexus-dialog-note">Puedes consultar la conexión, pero tu rol no permite administrarla.</p>
        : active ? <a className="nexus-primary" href={`https://dev.uonify.com/espacio/nexus`}>Gestionar conexión actual</a>
          : <p className="nexus-dialog-note">Este conector todavía no se puede conectar. Falta que Uonify termine de prepararlo; no tienes que hacer nada.</p>}
  </>;
  if (embedded) return content;
  return <div className="nexus-dialog-layer" role="presentation" onMouseDown={event => event.target === event.currentTarget && onClose()}>
    <section className="nexus-dialog" role="dialog" aria-modal="true" aria-labelledby="nexus-dialog-title">
      <header><h2 id="nexus-dialog-title">{item.name}</h2><button type="button" onClick={onClose} aria-label="Cerrar">×</button></header>
      {content}
    </section>
  </div>;
}

function Card({item, platform, onOpen}) {
  return <li className="nexus-card"><button type="button" onClick={() => onOpen(item)} aria-label={`Ver ${item.name}`}>
    <span className="nexus-card-mark" aria-hidden="true">{platform?.mark || item.name.slice(0, 1)}</span>
    <span><strong>{item.name}</strong><small>{item.description}</small></span><i aria-hidden="true">›</i>
  </button></li>;
}

export default function NexusCatalog({section, canManage, workspace, eligibility, stripeConnection, onStripeConnectionChanged}) {
  const [search, setSearch] = useState('');
  const [selected, setSelected] = useState(() => paypalReturn() ? NEXUS_CONNECTORS.find(item => item.id === 'payments-paypal') : null);
  const groups = useMemo(() => {
    const query = normalize(search.trim());
    const matches = item => !query || normalize(`${item.name} ${item.description} ${item.category || ''}`).includes(query);
    const eligible = item => {
      if (item.platform !== 'payments') return true;
      const code = item.id.slice('payments-'.length);
      return eligibility?.status === 'READY'
        && eligibility.value.providers.some(provider => provider.provider_code === code && provider.eligible);
    };
    const applicationItems = section === 'all' ? NEXUS_APPS.filter(matches) : [];
    const connectorGroups = NEXUS_PLATFORMS.filter(platform => section === 'all' || section === platform.id).map(platform => ({
      platform,
      items: NEXUS_CONNECTORS.filter(item => item.platform === platform.id && eligible(item) && matches(item)),
    })).filter(group => group.items.length);
    return {applicationItems, connectorGroups};
  }, [search, section, eligibility]);
  const count = groups.applicationItems.length + groups.connectorGroups.reduce((total, group) => total + group.items.length, 0);
  return <div className="nexus-catalog">
    <header className="nexus-page-header"><div><p className="eyebrow">TUS HERRAMIENTAS, CONECTADAS</p><h1>NEXUS</h1><p>Conecta proveedores una vez y habilita sus capacidades en los módulos autorizados.</p></div>
      <label className="nexus-search"><span aria-hidden="true">⌕</span><input type="search" aria-label="Buscar conexiones" placeholder="Buscar conexiones" value={search} onChange={event => setSearch(event.target.value)} /></label>
    </header>
    {section === 'payments' && eligibility?.status === 'LOADING' ? <div className="notice" role="status">Comprobando proveedores disponibles para el país legal de esta empresa…</div> : null}
    {section === 'payments' && eligibility?.status === 'ERROR' ? <div className="notice is-error" role="alert">No se pudo comprobar la disponibilidad regional. NEXUS no habilitará proveedores hasta validarla.</div> : null}
    {section === 'payments' && stripeConnection?.status === 'ACTION_REQUIRED' ? <div className="notice" role="status">Stripe está conectado, pero la cuenta todavía requiere completar información.</div> : null}
    {section === 'payments' && stripeConnection?.status === 'ERROR' ? <div className="notice is-error" role="alert">{stripeConnection.message || 'No se pudo consultar el estado actual de Stripe.'}</div> : null}
    {!count ? <div className="nexus-empty" role="status"><h2>No encontramos esa conexión</h2><p>Prueba con otro nombre o consulta todas las secciones.</p></div> : null}
    {groups.applicationItems.length ? <section className="nexus-group"><header><h2>Conexiones disponibles</h2><span>{groups.applicationItems.length}</span></header><ul>{groups.applicationItems.map(item => <Card key={item.id} item={item} onOpen={setSelected} />)}</ul></section> : null}
    {groups.connectorGroups.map(({platform, items}) => <section className="nexus-group" key={platform.id}><header><div><h2>{platform.name}</h2><p>{platform.summary}</p></div><span>{items.length}</span></header><ul>{items.map(item => <Card key={item.id} item={item} platform={platform} onOpen={setSelected} />)}</ul></section>)}
    <ConnectorDialog item={selected} canManage={canManage} workspace={workspace} eligibility={eligibility}
      stripeConnection={stripeConnection} onStripeConnectionChanged={onStripeConnectionChanged}
      onClose={() => setSelected(null)} />
  </div>;
}
