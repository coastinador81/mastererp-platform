import React from 'react';
import WorkspaceCard from '../../../../shared/workspace/WorkspaceCard.jsx';
import {NEXUS_PLATFORMS} from './model/nexusCatalog.ts';

export default function NexusNavigation({section, navigate}) {
  return <nav className="finance-navigation nexus-navigation" aria-label="Secciones de NEXUS">
    <WorkspaceCard application="NEXUS" showSelectedIcon value="nexus" options={[{value: 'nexus', label: 'NEXUS', icon: 'nexus'}]} onChange={() => {}} />
    <p className="nav-caption">CONEXIONES</p>
    <a href="#/all" title="Todas las conexiones" aria-current={section === 'all' ? 'page' : undefined} onClick={() => navigate('all')}><span className="nexus-nav-mark" aria-hidden="true">⌘</span><span className="finance-nav-label">Todas</span></a>
    {NEXUS_PLATFORMS.map(item => <a key={item.id} href={`#/${item.id}`} title={item.name} aria-current={section === item.id ? 'page' : undefined} onClick={() => navigate(item.id)}>
      <span className="nexus-nav-mark" aria-hidden="true">{item.mark}</span><span className="finance-nav-label">{item.name}</span>
    </a>)}
  </nav>;
}
