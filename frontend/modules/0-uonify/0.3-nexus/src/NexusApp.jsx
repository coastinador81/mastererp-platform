import React, {useEffect, useState} from 'react';
import {useWorkspace} from '../../../../app-shell/src/session.jsx';
import ApplicationShell from '../../../../shared/ui/ApplicationShell.jsx';
import NexusCatalog from './NexusCatalog.jsx';
import NexusNavigation from './NexusNavigation.jsx';
import {NEXUS_PLATFORMS} from './model/nexusCatalog.ts';

const sections = new Set(['all', ...NEXUS_PLATFORMS.map(item => item.id)]);
const currentSection = () => {
  const value = location.hash.replace(/^#\/?/, '').split('/')[0];
  return sections.has(value) ? value : 'all';
};

export default function NexusApp() {
  const workspace = useWorkspace();
  const [section, setSection] = useState(currentSection);
  useEffect(() => {
    const change = () => setSection(currentSection());
    addEventListener('hashchange', change);
    return () => removeEventListener('hashchange', change);
  }, []);
  const permissions = workspace.context?.permissions || [];
  const canManage = permissions.includes('uonify.connections.manage');
  const navigate = value => { location.hash = `/${value}`; };
  let content;
  if (workspace.authenticating) content = <section className="nexus-loading" role="status"><span aria-hidden="true" /><p>Preparando NEXUS…</p></section>;
  else if (!workspace.signedIn) content = <section className="nexus-welcome"><p className="eyebrow">NEXUS</p><h1>Todas tus conexiones, bajo tu control.</h1><p>Accede con tu cuenta Uonify para consultar las integraciones disponibles.</p><button className="primary" onClick={workspace.startLogin}>Acceder</button></section>;
  else if (workspace.loading) content = <section className="nexus-loading" role="status"><span aria-hidden="true" /><p>Preparando tu espacio de trabajo…</p></section>;
  else if (!workspace.tenant || !workspace.company) content = <div className="notice">Selecciona un espacio y una empresa para continuar.</div>;
  else content = <NexusCatalog section={section} canManage={canManage} workspace={workspace} />;
  return <ApplicationShell workspace={workspace} currentApp="nexus" brand="NEXUS" brandHref="#/all" contextLabel={section} contextKey={[workspace.signedIn, workspace.tenant, workspace.company].join(':')} className="nexus-application" navigation={<NexusNavigation section={section} navigate={navigate} />} error={workspace.error}>
    {content}
  </ApplicationShell>;
}
