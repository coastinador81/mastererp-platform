import React, {useEffect, useRef, useState} from 'react';
import {useWorkspace} from '../../../../app-shell/src/session.jsx';
import ApplicationShell from '../../../../shared/ui/ApplicationShell.jsx';
import NexusCatalog from './NexusCatalog.jsx';
import NexusNavigation from './NexusNavigation.jsx';
import {NEXUS_PLATFORMS} from './model/nexusCatalog.ts';
import {completeStripeOnboarding, readStripeConnection, readStripeReturn} from './api/stripeOnboarding.js';
import {providerReturnUrl} from './api/providerReturn.mjs';
import {readProviderEligibility} from './api/providerEligibility.js';

const sections = new Set(['all', ...NEXUS_PLATFORMS.map(item => item.id)]);
const currentSection = () => {
  const value = location.hash.replace(/^#\/?/, '').split('/')[0];
  return sections.has(value) ? value : 'all';
};

function StandaloneNexusApp() {
  const workspace = useWorkspace();
  const [section, setSection] = useState(currentSection);
  const [stripeReturn] = useState(readStripeReturn);
  const [stripeResult, setStripeResult] = useState(stripeReturn ? {status: 'VERIFYING'} : null);
  const [eligibility, setEligibility] = useState(null);
  const [stripeConnection, setStripeConnection] = useState(null);
  const stripeCompletionStarted = useRef(false);
  useEffect(() => {
    const change = () => setSection(currentSection());
    addEventListener('hashchange', change);
    return () => removeEventListener('hashchange', change);
  }, []);
  useEffect(() => {
    if (!stripeReturn || !workspace.signedIn || workspace.loading || !workspace.tenant || !workspace.company) return;
    if (stripeCompletionStarted.current) return;
    stripeCompletionStarted.current = true;
    completeStripeOnboarding(workspace, stripeReturn).then(result => {
      setStripeResult(result);
      setStripeConnection(result);
      if (stripeReturn.flow === 'refresh' && result.action?.type === 'REDIRECT') {
        window.location.assign(result.action.url);
      }
    }).catch(error => {
      setStripeResult({status: 'ERROR', message: error?.message || 'No se pudo verificar Stripe.'});
    });
  }, [stripeReturn, workspace.signedIn, workspace.loading, workspace.tenant, workspace.company]);
  useEffect(() => {
    if (!workspace.signedIn || workspace.loading || !workspace.tenant || !workspace.company) return;
    let current = true;
    setStripeConnection({status: 'LOADING'});
    readStripeConnection(workspace).then(value => current && setStripeConnection(value))
      .catch(error => current && setStripeConnection({status: 'ERROR', message: error?.message}));
    return () => { current = false; };
  }, [workspace.signedIn, workspace.loading, workspace.tenant, workspace.company]);
  useEffect(() => {
    if (!workspace.signedIn || workspace.loading || !workspace.tenant || !workspace.company) return;
    let current = true;
    setEligibility({status: 'LOADING'});
    readProviderEligibility(workspace).then(value => current && setEligibility({status: 'READY', value}))
      .catch(() => current && setEligibility({status: 'ERROR'}));
    return () => { current = false; };
  }, [workspace.signedIn, workspace.loading, workspace.tenant, workspace.company]);
  const permissions = workspace.context?.permissions || [];
  const canManage = permissions.includes('uonify.connections.manage');
  const navigate = value => { location.hash = `/${value}`; };
  let content;
  if (workspace.authenticating) content = <section className="nexus-loading" role="status"><span aria-hidden="true" /><p>Preparando NEXUS…</p></section>;
  else if (!workspace.signedIn) content = <section className="nexus-welcome"><p className="eyebrow">NEXUS</p><h1>Todas tus conexiones, bajo tu control.</h1><p>Accede con tu cuenta Uonify para consultar las integraciones disponibles.</p><button className="primary" onClick={workspace.startLogin}>Acceder</button></section>;
  else if (workspace.loading) content = <section className="nexus-loading" role="status"><span aria-hidden="true" /><p>Preparando tu espacio de trabajo…</p></section>;
  else if (!workspace.tenant || !workspace.company) content = <div className="notice">Selecciona un espacio y una empresa para continuar.</div>;
  else content = <><StripeReturnNotice result={stripeResult} /><NexusCatalog section={section} canManage={canManage}
    workspace={workspace} eligibility={eligibility} stripeConnection={stripeConnection}
    onStripeConnectionChanged={setStripeConnection} /></>;
  return <ApplicationShell workspace={workspace} currentApp="nexus" brand="NEXUS" brandHref="#/all" contextLabel={section} contextKey={[workspace.signedIn, workspace.tenant, workspace.company].join(':')} className="nexus-application" navigation={<NexusNavigation section={section} navigate={navigate} />} error={workspace.error}>
    {content}
  </ApplicationShell>;
}

function StripeReturnNotice({result}) {
  if (!result) return null;
  if (result.status === 'VERIFYING') return <div className="notice" role="status">Verificando la conexión con Stripe…</div>;
  if (result.status === 'ERROR') return <div className="notice is-error" role="alert">{result.message}</div>;
  if (result.status === 'CONNECTED') return <div className="notice is-success" role="status">Stripe quedó conectado para esta empresa.</div>;
  const continueUrl = result.action?.type === 'REDIRECT' ? result.action.url : null;
  return <div className="notice" role="status">Stripe necesita información adicional.
    {continueUrl ? <a className="nexus-return-action" href={continueUrl}>Continuar verificación en Stripe</a> : null}
  </div>;
}

/** Keep registered provider callbacks working while management moves into Uonify. */
export default function NexusApp() {
  const destination = providerReturnUrl(location);
  useEffect(() => {
    if (destination) window.location.replace(destination);
  }, [destination]);
  return destination ? <p role="status">Volviendo a las conexiones de Uonify…</p> : <StandaloneNexusApp />;
}
